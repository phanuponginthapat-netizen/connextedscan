<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.
<!-- LOVABLE:END -->

- Face recognition uses only manually enrolled/visitor face rows; attendance snapshots are evidence and must never become identity templates, preventing false-positive profile contamination.
- Cloud attendance re-verifies the submitted 512-d ArcFace embedding against the claimed person before recording or opening the door, so a device key alone cannot assert identity.
- Standalone kiosk and local admin share the All-in-One blue/white/green visual language, with Sora-style headings and Manrope-style body text, so both modes feel like one product.
- Licenses are Ed25519-signed `FG1.<payload>.<sig>` keys issued by a server function (private key in a secret) and verified offline in `agent/facegate_license.py`; an expired/invalid license only shows a warning and never blocks scanning.
- Installers: Windows Setup.exe via `bundle/facegate-setup.iss` (Inno Setup) and Linux `.deb` via `bundle/build-deb.sh`, both built from the packaged bundle in CI.
- Standalone parity uses the local authenticated FastAPI endpoints and SQLite, not cloud requests, so school operations remain available offline; test local flows with an isolated data directory.
