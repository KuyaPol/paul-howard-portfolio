# Asset License Register

Last updated: 24 November 2026.

This register documents the fonts, libraries, images, icons, and documents used by the portfolio. It is a working audit, not a legal opinion.

## Fonts

| Asset | Source | License / status | Notes |
|---|---|---|---|
| `fonts/Syne-variable.ttf` | Syne Project Authors | SIL Open Font License 1.1; notice preserved in `fonts/Syne-OFL.txt` | Bundled and served locally. |
| `fonts/Manrope-variable.ttf` | Manrope Project Authors | SIL Open Font License 1.1; notice preserved in `fonts/Manrope-OFL.txt` | Bundled and served locally. |
| IBM Plex Mono | Google Fonts / IBM Plex project | Believed to be SIL Open Font License 1.1; not bundled in this repository | Loaded from Google Fonts. The repository does not include a local license notice. The referrer policy on the font request has been set to `no-referrer`. |

## Runtime dependencies

| Package | Version | License | Use |
|---|---|---|---|
| `three` | 0.187.0 | MIT | Optional 3D scene. Loaded only when the scene is allowed to start. |
| `gsap` | 3.15.1 | GSAP Standard "no charge" license per package metadata | Scroll and motion coordination. Owner should confirm the current GSAP terms for the deployed use case. |
| `esbuild` | 0.28.2 | MIT | Build tool only; not deployed as runtime code. |
| `wrangler` | 4.162.0 | MIT OR Apache-2.0 | Local development and deployment tooling only. |

## Images, icons, and graphics

| Asset | Source / status | Notes |
|---|---|---|
| `favicon.svg` | Unverified / believed to be project-created | No license or provenance note was found in the repository. Owner confirmation required. |
| `assets/network/hero-network-static.svg` | Unverified / believed to be project-created | Used as the static Browser Tracker preview. Owner confirmation required. |
| `assets/docs/SEREIN_Full_Project_Proposal_Paul_Howard_Chavez.pdf` | Project document by Paul Howard | Not a third-party asset. |
| `assets/docs/SEREIN_Project_Case_Study.pdf` | Project document by Paul Howard | Not a third-party asset. | Public case study PDF; metadata is anonymous in the supplied file, content attributes authorship to Paul Howard Chavez. |
| SVG network threads in `beyond-the-portfolio/index.html` | Inline decorative SVG | No external source or third-party logo. |

## Extension assets

The Browser Tracker extension contains no bundled images, icons, or external media beyond its HTML, CSS, and JavaScript. It does not load remote scripts, styles, fonts, or media.

## Verification notes

- `npm audit --audit-level=moderate` reported 0 vulnerabilities at the time of this audit.
- No raster images or third-party logos were found in the production HTML.
- No analytics, advertising, or tracking pixels are included in the portfolio.
- The Google Fonts request for IBM Plex Mono should be treated as a third-party data transfer until the font is self-hosted or removed.
- Unverified assets must not be represented as licensed or endorsed by a third party.
