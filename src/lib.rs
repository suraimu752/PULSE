//! PULSE (Process Usage and Load Surveillance Engine)
//!
//! Phase 1 splits the program into a sampler thread and a Slint UI thread.
//! Collectors publish aggregated snapshots; the UI never calls Windows APIs.

mod accessnote;
mod aggregate;
mod collector;
mod config;
mod cpudetail;
mod devices;
mod format;
mod gpuagg;
mod history;
mod launch;
mod metric;
#[cfg(feature = "mock")]
mod mock;
mod model;
mod names;
mod netadapter;
#[cfg(any(test, feature = "ui"))]
mod pick;
mod platform;
mod present;
#[cfg(any(test, feature = "ui"))]
mod rank;
mod sampler;
mod selfmeter;
mod series;
mod sort;
pub mod theme;
#[cfg(feature = "ui")]
mod uiprefs;

#[cfg(feature = "ui")]
mod ui;

pub use aggregate::aggregate;
pub use collector::{MetricEnricher, SystemProbe};
pub use config::{history_capacity, CPU_SAMPLE_INTERVAL, HISTORY_WINDOW, MEMORY_SAMPLE_INTERVAL};
pub use history::{align_right, RingBuffer};
pub use launch::LaunchOptions;
pub use metric::MetricValue;
pub use model::{ProcessKey, ProcessSnapshot, RawProcess, RawSample, ResourceId, Snapshot};
pub use present::top_entries;
pub use present::{present_detail, present_rows, status_line, DetailText, PresentedRow};
pub use sampler::{PublishedSample, SamplerCore, SamplerHandle};
pub use sort::{SortColumn, SortDirection};

/// Start the sampler and, when the `ui` feature is enabled, the window.
///
/// Without the `ui` feature this returns an error. The Windows collectors can
/// still be linked for tests and `cargo check`.
pub fn run() -> Result<(), String> {
    run_with(LaunchOptions::from_env()?)
}

pub fn run_with(options: LaunchOptions) -> Result<(), String> {
    #[cfg(feature = "ui")]
    {
        ui::run(options)
    }
    #[cfg(not(feature = "ui"))]
    {
        let _ = options;
        Err("PULSE was built without the ui feature, so there is no window to open.".to_string())
    }
}

#[cfg(test)]
mod windows_manifest {
    #[test]
    fn elevation_is_require_administrator_and_bins_only() {
        let manifest = include_str!("../assets/windows/pulse.exe.manifest");
        assert!(
            manifest.contains("requireAdministrator"),
            "the embedded manifest must request elevation"
        );
        assert!(
            !manifest.contains("asInvoker"),
            "the manifest must not fall back to asInvoker"
        );
        let build = include_str!("../build.rs");
        assert!(
            build.contains("requireAdministrator"),
            "the MSVC build must refuse to ship without this level"
        );
        assert!(
            build.contains("rustc-link-arg-bin=PULSE"),
            "MSVC elevation is attached to the PULSE bin"
        );
        assert!(
            build.contains("1 24"),
            "the manifest is a resource, not a bare /MANIFESTUAC flag"
        );
        assert!(
            !build.contains("MANIFESTUAC"),
            "/MANIFESTUAC does not embed a manifest when the linker is not writing one"
        );
        assert!(
            !build.contains("rustc-link-arg-bins"),
            "the bins-wide form is broader than the named bin"
        );
        assert!(
            !build.contains("cargo:rustc-link-arg="),
            "cargo:rustc-link-arg would also stamp test binaries"
        );
        let wrap = include_str!("../assets/windows/link-wrap.sh");
        assert!(
            wrap.contains("PULSE.exe"),
            "the GNU linker adds the manifest only for PULSE.exe"
        );
        let config = include_str!("../.cargo/config.toml");
        assert!(config.contains("link-wrap.sh"));
        let package = include_str!("../Cargo.toml");
        assert!(
            package.contains("test = false"),
            "src/main.rs has no tests; CI runs --lib --tests so it does not launch the bin harness"
        );
    }

    #[test]
    fn application_icon_is_original_and_multi_resolution() {
        let svg = include_str!("../assets/icon/pulse.svg");
        assert!(
            svg.contains("GPL-3.0-only"),
            "the icon source must name the project license"
        );
        assert!(svg.contains("PULSE contributors"));
        assert!(
            svg.contains("#8fd9c4")
                && svg.contains("#23282a")
                && svg.contains("#1b1f21")
                && svg.contains("#4f7a6a")
        );
        assert!(
            svg.contains("hand-vectorised"),
            "the icon records that the chosen design was redrawn as vectors"
        );
        let sizes = ico_sizes(include_bytes!("../assets/icon/pulse.ico"));
        assert_eq!(sizes, vec![16, 20, 24, 32, 40, 48, 64, 256]);
        let window_icon = include_bytes!("../assets/icon/pulse-256.png");
        assert!(window_icon.starts_with(b"\x89PNG\r\n\x1a\n"));
        assert_eq!(png_size(window_icon), (256, 256));
        let ui = include_str!("../ui/app.slint");
        assert!(
            ui.contains("../assets/icon/pulse-256.png"),
            "the Slint window must use the 256px icon"
        );
        let build = include_str!("../build.rs");
        assert!(
            build.contains("1 ICON"),
            "the resource script must include the icon"
        );
        assert!(build.contains("pulse.ico"));
        let wrap = include_str!("../assets/windows/link-wrap.sh");
        assert!(wrap.contains("1 ICON"));
        assert!(wrap.contains("pulse.ico"));
        let checker = include_str!("../assets/windows/assert-pe-resources.ps1");
        assert!(
            checker.contains("RT_GROUP_ICON"),
            "CI must look for the icon group, not the word ICON in VERSIONINFO"
        );
        for required in ["3", "14", "16", "24"] {
            assert!(
                checker.contains(required),
                "the PE check must require resource type {required}"
            );
        }
        assert!(include_str!("../.github/workflows/ci.yml").contains("assert-pe-resources.ps1"));
        assert!(
            include_str!("../.github/workflows/release.yml").contains("assert-pe-resources.ps1")
        );
        let notice = include_str!("../NOTICE");
        assert!(notice.contains("GPL-3.0-only"));
        assert!(notice.contains("assets/icon/"));
    }

    fn ico_sizes(bytes: &[u8]) -> Vec<u16> {
        assert!(bytes.len() >= 6, "ico header");
        assert_eq!(&bytes[0..4], &[0, 0, 1, 0], "ICONDIR type 1");
        let count = u16::from_le_bytes([bytes[4], bytes[5]]) as usize;
        let mut sizes = Vec::with_capacity(count);
        for index in 0..count {
            let at = 6 + index * 16;
            let width = bytes[at];
            let height = bytes[at + 1];
            assert_eq!(width, height, "icon images are square");
            let side = if width == 0 { 256 } else { u16::from(width) };
            let len = u32::from_le_bytes(bytes[at + 8..at + 12].try_into().unwrap()) as usize;
            let offset = u32::from_le_bytes(bytes[at + 12..at + 16].try_into().unwrap()) as usize;
            let image = &bytes[offset..offset + len];
            assert!(
                image.starts_with(b"\x89PNG\r\n\x1a\n"),
                "icon image {side} is a PNG"
            );
            assert_eq!(png_size(image), (u32::from(side), u32::from(side)));
            sizes.push(side);
        }
        sizes
    }

    fn png_size(png: &[u8]) -> (u32, u32) {
        assert_eq!(&png[12..16], b"IHDR");
        let width = u32::from_be_bytes(png[16..20].try_into().unwrap());
        let height = u32::from_be_bytes(png[20..24].try_into().unwrap());
        (width, height)
    }
}
