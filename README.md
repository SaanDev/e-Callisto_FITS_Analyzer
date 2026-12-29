# e-CALLISTO FITS Analyzer (v3.4.0)

A free desktop application for viewing, processing and analysing e-CALLISTO solar radio FITS data, together with solar images and space weather data for the same event. It runs on Windows, macOS and Linux.

[Website](https://ecallistoanalyzer.org) | [User guide](https://ecallistoanalyzer.org/guide/) | [Tutorials](https://ecallistoanalyzer.org/tutorials/) | [Releases](https://github.com/SaanDev/e-Callisto_FITS_Analyzer/releases)

## What's new in v3.4.0

### Several events on one spectrum

- The **Analysis Sessions** panel keeps a named session for each lane (A1f, A1h, B1 ...), with its own maximum intensities and Analyzer fit.
- The band splitting window holds several Type II events. Each has its own points, fits and results, and you can save one event or all of them on one graph.
- Results are exported as Excel, CSV, TXT or JSON with one summary row per event, and the project report has a part for each session and event.

### Spectra from images

- **File → Import from Image…** turns a PNG, JPG, GIF, TIFF or BMP picture of a spectrum into a FITS file with real time and frequency axes. You can then analyse it like any other file, in the full app and in Lite.
- You type two values for each axis, and the app reads the intensity from the colours. The file is always marked as made from an image.
- Where a burst is brighter than the picture's colour scale, its true peak is lost and shock speeds can be 10% off or more. The app warns you when this happens.

### Type II results

- Bands are fitted automatically or manually. The Alfvén speed and magnetic field are given for both the initial and the average shock speed, with errors.
- **Compare Models** shows the results for all five density models, and **Repeat Picks** measures how much they depend on the points you pick.
- **Analysis → Shock and CME Heights** draws the radio shock and the CME on one height graph.

### Interface

- Every window fits the screen, from a small laptop to a 4K monitor, and the controls are more compact.
- The band splitting window is simpler: results are at the top, and you can zoom while picking, drag a point to correct it and undo any change.
- **View → Language** changes the windows to Spanish or German (beta) without a restart.
- **Update and Restart** installs a new version from inside the app.
- Linux has `.rpm` and AppImage packages as well as the `.deb`.

### Before you compare with older results

Projects from v3.2.0 and later open in v3.4.0. The magnetic field B can differ from earlier versions because its calculation is more accurate; saved results stay as they are until you press **Calculate**. Some frequencies and times are also corrected, mainly for Learmonth data, receivers with uneven channel steps and recordings with gaps. The [release notes](docs/release_notes/RELEASE_NOTES_v3.4.0.md) give the details.

## Download

Get the installer from the [Releases page](https://github.com/SaanDev/e-Callisto_FITS_Analyzer/releases). Lite is a smaller edition with only the radio part of the app. Choose the file whose name ends like this (`amd64` means x64):

| System | Full application | Lite |
|---|---|---|
| Windows 10 or 11 (x64) | `_Setup.exe` | `_Setup_lite.exe` |
| Windows 11 on ARM | `_Setup_arm64.exe` | `_Setup_lite_arm64.exe` |
| macOS 13 or later (Apple silicon) | `_macOS_arm64.dmg` | `_macOS_lite_arm64.dmg` |
| Debian, Ubuntu | `_amd64.deb`, `_arm64.deb` | `_lite_amd64.deb`, `_lite_arm64.deb` |
| Fedora, RHEL 10, Rocky Linux 10, AlmaLinux 10 | `_amd64.rpm`, `_arm64.rpm` | `_lite_amd64.rpm`, `_lite_arm64.rpm` |
| openSUSE (x64) | `_amd64.rpm` | `_lite_amd64.rpm` |
| Other Linux distributions | `_amd64.AppImage`, `_arm64.AppImage` | `_lite_amd64.AppImage`, `_lite_arm64.AppImage` |

- The installers are not signed. Windows warns about an unknown publisher. On macOS, right click the app and choose **Open** the first time, or allow it in **System Settings → Privacy & Security**.
- The Linux packages need glibc 2.35 or newer on x64 and 2.39 or newer on arm64. Make an AppImage executable with `chmod +x` before you run it.
- If plots are not drawn correctly on Linux, start the app with `CALLISTO_FORCE_SOFTWARE_OPENGL=1`. If the mouse or keyboard misbehaves on Wayland, try `CALLISTO_PREFER_QT_XCB=1`.

## Main features

- Open `.fit`, `.fits`, `.fit.gz` and `.fits.gz` files, and combine them in time or frequency.
- Download e-CALLISTO, Learmonth and STEREO/SWAVES radio data.
- Subtract the background, clean radio interference, isolate bursts, plot light curves and process whole folders.
- Analyse Type II bursts: drift rate, shock speed and height with five density models, and the magnetic field from band splitting.
- Analyse SDO, SOHO, STEREO and GOES/SUVI images: difference images, movies, CME tracking, lengths and areas on the solar surface, and PFSS magnetic field models.
- Fit CMEs and their shocks in 3D with the GCS model.
- View GOES X-ray and proton flux, the CME catalogue, Dst, Kp and the geomagnetic response to an event.
- Save everything in one `.efaproj` project, and export figures for publication, FITS files and a PDF report.

The full user guide is in the app under **Help → User Guide** (F1).

## Run from source

Python 3.12 is recommended. In an activated virtual environment, run:

```sh
python scripts/install_requirements.py
python src/main.py
```

See [Build and packaging](docs/build/build-and-packaging.md) to make installers, [Project structure](docs/architecture.md) for the code and tests, and [Lite's README](lite/README.md) for the Rust edition.

## Citation

If you use this software in your research, please cite:

> G. L. S. S. Liyanage, J. Adassuriya, K. P. S. C. Jayaratne, C. Monstein, and P. K. Manoharan.
> "e-CALLISTO FITS analyzer: a software framework for CALLISTO solar radio data."
> *RAS Techniques and Instruments*, **5**, rzag056, 2026.
> DOI: [10.1093/rasti/rzag056](https://doi.org/10.1093/rasti/rzag056)

```bibtex
@article{liyanage2026ecallistofitsanalyzersoftware,
      title={e-CALLISTO FITS analyzer: a software framework for CALLISTO solar radio data},
      author={Liyanage, G L S S and Adassuriya, J and Jayaratne, K P S C and Monstein, C and Manoharan, P K},
      journal={RAS Techniques and Instruments},
      volume={5},
      pages={rzag056},
      year={2026},
      month={01},
      issn={2752-8200},
      doi={10.1093/rasti/rzag056},
      url={https://doi.org/10.1093/rasti/rzag056},
}
```

## Support

Report problems with **About → Report a Bug...** in the app or on [GitHub Issues](https://github.com/SaanDev/e-Callisto_FITS_Analyzer/issues). You can support the development on [GitHub Sponsors](https://github.com/sponsors/SaanDev/).

## Credits and licence

Developed by **Sahan S. Liyanage**, Astronomical and Space Science Unit, University of Colombo, Sri Lanka. Released under the [MIT License](LICENSE).
