# ライセンス

確認日: 2026-11-24（依存）。2026-12-08 にアプリアイコンを足した。依存は変えていない。対象は `Cargo.lock` を解決した依存です。Phase 5 で実行時のクレートは増やしていない。`cargo-deny` はインストールしていない。直接依存は下表のまま、GPL-3.0-only と両立する選択だけを使う。

## このリポジトリ

`GPL-3.0-only`。`LICENSE` は GNU GPL 第 3 版の全文です。

Copyright (C) 2026 PULSE contributors

## 直接依存

| クレート | バージョン | クレートの SPDX | PULSE での選択 |
| --- | --- | --- | --- |
| slint | 1.19.0 | `GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR LicenseRef-Slint-Software-3.0` | **GPL-3.0-only** |
| slint-build | 1.19.0（ビルド時のみ） | 上と同じ | **GPL-3.0-only** |
| windows | 0.62.2 | `MIT OR Apache-2.0` | どちらも GPL-3.0 と組み合わせられる。論理 CPU 用に `Win32_System_Diagnostics_Etw`、`Win32_System_Time`、`Win32_UI_Shell`、トークンの昇格状態用に `Win32_Security` を有効にした。新しいクレートは足していない |

Slint のロイヤリティフリーライセンス（デスクトップ向け、AboutSlint などの帰属が条件）と商用ライセンスは使いません。GPL-3.0-only を選ぶことで、PULSE 全体を GPL-3.0-only のまま配布できます。Slint 自身の説明でも、オープンソースのアプリは GPLv3 を使う、とされています。

`compat-1-18` を有効にしています。これは将来の Slint とのソース互換のための feature で、別ライセンスではありません。

有効にした Slint の feature: `std`、`backend-default`、`renderer-femtovg`、`renderer-software`、`accessibility`、`compat-1-18`。`system-tray` は無効です。

## 開発時だけ使うテスト用クレート

`i-slint-backend-testing` 1.19.0 は dev-dependency です。ヘッドレスでレイアウトを検査します。ライセンスは GPL-3.0-only、または Slint Royalty-free / Software license のデュアルです。このリポジトリは GPL-3.0-only として使うので、GPL 側に合わせます。実行ファイルにはリンクしません。

## 開発用スキル（バイナリにはリンクしない）

UI の設計メモとして、次のスキル一式を `.cursor/skills/` に同梱した。実行ファイルには含めない。取り込み時に各リポジトリの `LICENSE` を読み、下の SHA の内容と一致することを確認した。`vercel-labs/agent-skills` はライセンスファイルが無いため入れていない。

| スキル | 入手元 | コミット | ライセンスファイル |
| --- | --- | --- | --- |
| impeccable | https://github.com/pbakaus/impeccable （`.cursor/skills/impeccable/`） | `b49177d32788f2dc585c42831d845dacf1ebed2c` | Apache-2.0（`LICENSE` と `NOTICE.md`） |
| taste-skill | https://github.com/Leonxlnx/taste-skill （`skills/taste-skill/`） | `f6b76575f949707b4e3c37cd86cb44b0b98643e8` | MIT |
| emil-design-eng | https://github.com/emilkowalski/skills （`skills/emil-design-eng/`） | `64eb3deb9a5fbfa041faf783e0bc3fd635872e9c` | MIT |
| anything-frontend-art-direction | https://github.com/RNA4219/anything-frontend-art-direction | `f5df625dbc577d6a3ca28e13ef09e39b135b4a6f` | MIT（`LICENSE` と `NOTICE.md`） |

Apache-2.0 と MIT は GPL-3.0-only と組み合わせられる。いずれも実行ファイルにはリンクしない。同梱した `LICENSE` を残すことで表示義務を満たし、ライセンス条件自体は変えていない。

taste-skill の上流フォルダには、その説明文が Wikimedia Commons / Unsplash の CC0・CC-BY・CC-BY-SA としている参考写真がある。画面にもスキルの文章にも使っていないため、画像ファイルは同梱していない。残しているのは `SKILL.md`、`LICENSE`、および写真以外の文章とスクリプトである。

anything-frontend-art-direction は MIT で、PULSE の GPL-3.0-only と両立する。`LICENSE` と `NOTICE.md` はコミット `f5df625dbc577d6a3ca28e13ef09e39b135b4a6f` のままである。同梱していないのは `examples/`（OFL 1.1 の埋め込みフォントを含む見本サイト）、`docs/shiomachi-film.png`、`docs/dead-air-fm.webp`、`data/typography/catalog.sqlite3` である。フォントファイルは入れていない。詳細は `.cursor/skills/anything-frontend-art-direction/VENDORED.md`。`sources.md` が指す外部文書は、この MIT では再ライセンスされない。今後の UI 意匠はこのスキルに従う（`AGENTS.md`）。

## アイコン

左ナビとハンバーガーの図形は、画像ファイルやアイコンフォントを使わず、`ui/app.slint` の `SideGlyph` に矩形で描いている。このリポジトリのソースの一部なので、ライセンスは GPL-3.0-only です。

アプリのアイコンは `assets/icon/pulse.svg` です。オーナーの依頼で画像生成ツールが作った図を、オーナーが選び、PULSE contributors が手でベクターに起こした。PULSE 自身の資産で、ライセンスは同じ GPL-3.0-only です。第三者の標章ではない。生成に使った JPEG はリポジトリに入れていません。`assets/icon/render_icon.py` が Python の標準ライブラリだけで PNG と `pulse.ico` を作ります。サードパーティのアイコン、フォント、ラスタライザは使っていません。

Microsoft の Fluent System Icons、Segoe MDL2 Assets、Segoe Fluent Icons からのコピーやトレースは含みません。サードパーティのアイコンセットも依存に入れていません。

## 間接依存

`cargo metadata --format-version 1` で、このロックファイルから到達できるパッケージを確認しました（ホストが Linux のため、Windows 専用の任意依存は CI のロック解決と差が出ることがあります。直接依存のライセンスは同じです）。

到達したパッケージに、次のものはありませんでした。

- GPL-2.0-only（`or-later` ではないもの）
- AGPL
- 非商用条項（`CC-BY-NC` など）
- ライセンス欄が空のもの

GPL-3.0 と組み合わせるうえで注意した複数ライセンスは次のとおりです。いずれも、GPL と両立する選択肢を取れます。

| ライセンス表記 | 例 | 扱い |
| --- | --- | --- |
| Slint の三者ライセンス | `slint`、`i-slint-core`、`i-slint-renderer-femtovg`、`i-slint-renderer-software` など | GPL-3.0-only を選択 |
| `MIT OR Apache-2.0 OR LGPL-2.1-or-later` | `r-efi` | MIT または Apache-2.0 として受け取る。LGPL-2.1-or-later も GPL-3.0 とは両立するが、寛容ライセンス側を選ぶ |
| `BSL-1.0` | `clipboard-win`、`error-code`（Slint 経由） | Boost Software License は GPL-3.0 と両立する |
| `Unicode-3.0` | ICU のデータクレート | GPL-3.0 と両立する |
| MIT、Apache-2.0、BSD-2-Clause、BSD-3-Clause、Zlib、ISC、Unlicense、0BSD、CC0-1.0 | 大多数 | GPL-3.0 と両立する |

`windows` クレートは Windows ターゲットだけでリンクします。

## 再確認の手順

依存のバージョンを上げたら、次を実行してこの文書を更新します。

```bash
cargo metadata --format-version 1
```

GPL-2.0-only、AGPL、非商用、または条件が不明なライセンスが増えていたら、そのクレートは取り込まないでください。
