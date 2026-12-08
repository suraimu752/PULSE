# Verify the release exe carries the administrator manifest, VERSIONINFO,
# and the application icon. Resource type ids are read from the PE
# directory, not from a string search: "ICON" inside VERSIONINFO is not
# an icon resource.
#
#   pwsh assets/windows/assert-pe-resources.ps1 -Path target/release/PULSE.exe
#   pwsh assets/windows/assert-pe-resources.ps1 -Path target/release/PULSE.exe -RejectVersion 1.0.0
param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$RejectVersion = ""
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Path)) {
    throw "missing $Path"
}

$bytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Path))
if ($bytes.Length -lt 0x40 -or $bytes[0] -ne 0x4D -or $bytes[1] -ne 0x5A) {
    throw "PULSE.exe is not an MZ executable"
}

$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$cargo = Join-Path $repo "Cargo.toml"
$version = (Select-String -Path $cargo -Pattern '^version = "([^"]+)"').Matches[0].Groups[1].Value
if ($RejectVersion -and $version -eq $RejectVersion) {
    throw "refusing to package $version"
}

$ascii = [System.Text.Encoding]::ASCII.GetString($bytes)
$utf16 = [System.Text.Encoding]::Unicode.GetString($bytes)
foreach ($text in @("requestedExecutionLevel", "requireAdministrator", "ProductName", "FileVersion")) {
    if (($ascii.IndexOf($text) -lt 0) -and ($utf16.IndexOf($text) -lt 0)) {
        throw "PULSE.exe is missing: $text"
    }
}
if ($ascii.Contains('level="asInvoker"') -or $utf16.Contains('level="asInvoker"')) {
    throw "PULSE.exe still requests asInvoker"
}
if (($ascii.IndexOf($version) -lt 0) -and ($utf16.IndexOf($version) -lt 0)) {
    throw "PULSE.exe is missing version $version"
}

function Read-U16([int]$Offset) {
    return [BitConverter]::ToUInt16($bytes, $Offset)
}
function Read-U32([int]$Offset) {
    return [BitConverter]::ToUInt32($bytes, $Offset)
}

$pe = [BitConverter]::ToInt32($bytes, 0x3C)
if ($pe -lt 0 -or ($pe + 24) -gt $bytes.Length) {
    throw "bad e_lfanew"
}
if ($bytes[$pe] -ne 0x50 -or $bytes[$pe + 1] -ne 0x45 -or $bytes[$pe + 2] -ne 0 -or $bytes[$pe + 3] -ne 0) {
    throw "missing PE signature"
}
$coff = $pe + 4
$sectionCount = [int](Read-U16 ($coff + 2))
$optionalSize = [int](Read-U16 ($coff + 16))
$optional = $coff + 20
if (($optional + $optionalSize) -gt $bytes.Length) {
    throw "optional header is truncated"
}
$magic = Read-U16 $optional
if ($magic -eq 0x20B) {
    $directories = $optional + 112
} elseif ($magic -eq 0x10B) {
    $directories = $optional + 96
} else {
    throw "unknown PE magic $magic"
}
if (($directories + 24) -gt ($optional + $optionalSize)) {
    throw "resource data directory is outside the optional header"
}
# Data directory index 2 is the resource table.
$resourceRva = Read-U32 ($directories + 16)
$resourceSize = Read-U32 ($directories + 20)
if ($resourceRva -eq 0 -or $resourceSize -eq 0) {
    throw "PULSE.exe has no resource directory"
}

$sectionTable = $optional + $optionalSize
function Convert-Rva([uint32]$Rva) {
    for ($i = 0; $i -lt $sectionCount; $i++) {
        $section = $sectionTable + (40 * $i)
        $virtual = Read-U32 ($section + 8)
        $address = Read-U32 ($section + 12)
        $rawSize = Read-U32 ($section + 16)
        $raw = Read-U32 ($section + 20)
        $span = [Math]::Max([uint32]$virtual, [uint32]$rawSize)
        if ($span -eq 0) { continue }
        if ($Rva -ge $address -and $Rva -lt ($address + $span)) {
            return [int]($raw + ($Rva - $address))
        }
    }
    throw "RVA $Rva is not in a section"
}

$resourceFile = Convert-Rva $resourceRva

function Read-Directory([int]$FileOffset) {
    $named = [int](Read-U16 ($FileOffset + 12))
    $ids = [int](Read-U16 ($FileOffset + 14))
    $entries = @()
    for ($i = 0; $i -lt ($named + $ids); $i++) {
        $entry = $FileOffset + 16 + (8 * $i)
        $name = Read-U32 $entry
        $data = Read-U32 ($entry + 4)
        $isName = (([int64]$name -band 0x80000000) -ne 0)
        $entries += [pscustomobject]@{
            Id     = $name
            Data   = $data
            IsName = $isName
        }
    }
    # Keep a one-entry directory as an array. PowerShell otherwise unwraps it
    # and `.Count` becomes null, which would reject a real single icon.
    return ,$entries
}

$root = Read-Directory $resourceFile
$types = @()
foreach ($entry in $root) {
    if (-not $entry.IsName) {
        $types += [int]$entry.Id
    }
}

# 3 = RT_ICON, 14 = RT_GROUP_ICON, 16 = RT_VERSION, 24 = RT_MANIFEST.
foreach ($required in @(3, 14, 16, 24)) {
    if ($types -notcontains $required) {
        throw "PULSE.exe resource directory is missing type $required (present: $($types -join ', '))"
    }
}

function Test-TypeHasChild([int]$TypeId) {
    foreach ($entry in $root) {
        if ($entry.IsName -or [int]$entry.Id -ne $TypeId) { continue }
        $subdirectory = (([int64]$entry.Data -band 0x80000000) -ne 0)
        if (-not $subdirectory) {
            throw "resource type $TypeId is not a directory"
        }
        $child = $resourceFile + [int]([int64]$entry.Data -band 0x7FFFFFFF)
        $children = Read-Directory $child
        if ($children.Count -lt 1) {
            throw "resource type $TypeId has no entries"
        }
        return
    }
    throw "resource type $TypeId was not found while checking its children"
}

# RT_GROUP_ICON and RT_ICON must both have a real entry. A type id with an
# empty directory would still be the wrong icon.
Test-TypeHasChild 14
Test-TypeHasChild 3

Write-Host "embedded requireAdministrator manifest and RT_GROUP_ICON: ok ($($bytes.Length) bytes, $version; types $($types -join ', '))"
