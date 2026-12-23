# Third-party notices

HaGemDex is an independent community plugin. Google, OpenAI and upstream maintainers do not sponsor or maintain this distribution.

## Codex transport

Copyright (c) 2026 poliucode. [antigravity-codex-mcp 2.2.0, revision 4850614](https://github.com/poliucode/antigravity-codex-mcp/tree/4850614bcdd4e0bddf4156c004c6462a4382a20c) supplies the Python package in `plugin/vendor/codex_mcp`. The original [MIT license](plugin/vendor/LICENSE) is included verbatim.

The client was adapted for worker resumption, per-turn access and separate cache names. Discovery includes additional desktop paths and CODEX_HOME handling. Diagnostics now persist only selected metadata on opt-in. Git auditing and package version files are retained from upstream. HaGemDex supplies the panel, ticket state machine, review and handover flow, chat binding and installer.

## JavaScript distribution

The generated board embeds these packages. Preserve these files with redistributions.

| Component | Version | Terms |
|---|---|---|
| @modelcontextprotocol/ext-apps | 1.7.5 | [Original licensing transition notice, Apache-2.0 and MIT texts](plugin/vendor/LICENSE-ext-apps) |
| @modelcontextprotocol/sdk | 1.32.2 | [MIT](licenses/sdk.txt) |
| zod | 4.6.7 | [MIT](licenses/zod.txt) |
| zod-to-json-schema | 3.25.2 | [ISC](licenses/zod-to-json-schema.txt) |

Additional build dependencies include [esbuild 0.25.12](licenses/esbuild.txt) and [Standard Schema spec 1.1.0](licenses/spec.txt). The lockfile pins the development tree. No upstream documentation or extra NOTICE file was bundled with the JavaScript libraries listed above.

## Artwork

The original cat and dragon mascots were generated with OpenAI ImageGen for this project. The logo, icons, banners and simulated screenshots may be copied and adapted under the repository MIT terms to the extent of the contributors’ rights. No rights to third-party names or marks are granted. Use distinct branding for forks that could be confused with this release.
