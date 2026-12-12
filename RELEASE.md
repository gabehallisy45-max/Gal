# GAL Cloud Alpha 0.2

This release adds the GAL web interface, bounded server-side chess calculation, timed games, and on-demand position analysis around the existing Alpha 0.1 move selector. It keeps the original live Stockfish integration and Tal default. The stand-alone launcher now identifies the UCI engine as Gal.

## Game review update

GAL now exports plain PGN through **Copy PGN** and provides a dedicated **Review** tab for the current game or an imported PGN. Review rates each move using comparable Stockfish lines when available. The tab displays per-side rating counts, evaluation differences, and recommended continuations. The opening reference is from the CC0 Lichess Openings project.

## Verification

- 35 Python tests passed, including Alpha 0.1 UCI regressions, live Stockfish responses, clock behavior, illegal moves, session isolation, timeout, targeted cancellation, and resource limits.
- Six Chromium Playwright tests passed. They exercised clicks and drag-and-drop, White and Black, underpromotion, restart, resign, settings, PGN navigation, real search data, cancellation, and layouts at 390, 768, and 1440 pixels. Touch selection and mobile analysis collapse were verified at 390 pixels.
- The Vite production build and Docker build succeeded. The non-root container with Stockfish 17.1 honored an assigned port and served the frontend routes and assets. It returned Morphy’s forced mate analysis, played the full `Qb8+ Nxb8 Rd8#` test sequence, reported checkmate, and shut down cleanly with exit code 0.
- The private Cloud portal runs the verified image. Public deployment remains pending a configured, authorized container host. The README gives the deployment steps.

## Resource sample and limits

The Linux amd64 image is approximately 218 MB. A warmed idle container measured **54.3 MiB RSS** for Uvicorn and **262.3 MiB RSS** for Stockfish with one worker, one engine thread, and a 24 MiB hash. These per-process measurements are a point-in-time sample. Start with at least one vCPU and **512 MiB RAM** for one worker; measure memory and queue latency under your expected traffic before increasing the worker count.

Game sessions live in process memory, expire after inactivity, and assume one service replica. The browser persists settings locally. Position analysis and game review are manual, and PGN import uses the main line, and the historical engine benchmark was not rerun for this web release. Native Windows GUI registration remains outside this verification; the UCI regression suite ran on Linux.
