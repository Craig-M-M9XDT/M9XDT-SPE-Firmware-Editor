# M9XDT AmpSuite v4.6.7 Pre-release

- Native desktop package targets for Windows x64, Linux x86_64, macOS Apple Silicon and macOS Intel.
- Platform-appropriate fonts, serial device labels and native macOS preference storage, preserving existing preferences.
- Read-only family compatibility summary for PK1–PK5, including the number of different reviewed layouts. Exact-profile write validation is unchanged.
- Platform packages run the same GUI and regression checks. macOS development bundles are not Developer ID signed or notarized; real amplifier testing is outstanding.

- **New name: M9XDT AmpSuite.** Independent amplifier monitoring, control, diagnostics and firmware tools.
- App title, navigation branding, About page, executable and download package use the new name. Existing features, repository URL and appearance preferences are unchanged.
- Not affiliated with or endorsed by SPE / Expert.

- The live dashboard has a discrete Connect/Disconnect button; all USB/serial and LAN address configuration lives under the auto-hiding top menu's Settings → Connection tab.
- Settings is no longer a permanent dashboard control. Missing connection details open the Connection tab, and a serial port must be explicitly chosen.
- Six domed, layered instrument-glass meter cards with metallic bezels, recessed digital readouts and needle shadows. Custom colours and wallpaper remain supported.
- Corrected the button-row sizing and glyph-induced key clipping found in the previous preview.
- Live amplifier is the default startup page, with rounded FCC-style control buttons.
- Front-panel options, backlight, preview, colours, artwork and ATU/filter segment lookup are collected in a hidden Settings window.
- Fixed excess menu borders and dismiss the unpinned menu after page selection.
- Additional documented band and manual L/C keys and confirmed power-off control. Tune/AUX shortcuts hand off to SPE's LAN web panel when disconnected; remote power-on is not implemented.
- Modern FCC-inspired dark application shell with an auto-hiding navigation bar. Hover at the top edge or press F10 to reveal it after the five-second timeout.
- Optional pinned menu and F11 full-screen mode, Esc/F11 to exit.
- The experimental firmware editing warning is confined to the Firmware editor page.
- Original analogue or segmented-bar dashboard. Customize each meter's needle/accent and peak-drag colour, the face tint and optional background image.
- Two-second sampled peak drag, three-second sampled average and sample-peak (PEP proxy) power views. A sample maximum is not measured RF PEP.
- Locally saved appearance preferences, including original image path and image strength.
- Separate predistortion compatibility research (PREDISTORTION.md).

All v4.6.2 connection, control, segment and preview features remain. Select the package for your operating system and CPU. Windows: extract the ZIP and run M9XDT-AmpSuite-v4.6.7.exe. Linux: extract the tar.gz and run the bundled executable. macOS: extract the ZIP for your architecture. The executable is unsigned. No firmware or proprietary SPE application assets are included.

v4.5 remains stable. Physical amplifier and LAN-UNIT testing is outstanding, including Taurus status compatibility. No predistortion algorithm, RF keying or firmware transfer is performed by this update.
