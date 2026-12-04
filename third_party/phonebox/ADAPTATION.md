# Adaptive Link integration

Upstream source and license are pinned in `UPSTREAM.json` and `LICENSE`.
The upstream widget implementations, editor, templates and desktop integrations
are reused directly. See `../../docs/PHONEBOX.md` for the complete catalog and setup.

Integration changes:

- Android is a library module of Adaptive Link, retaining the upstream Kotlin
  namespace. Resource names have a `phonebox_` prefix to avoid host collisions.
- The library manifest contributes its native activities/services and optional
  permissions, but no second launcher or application-wide theme/backup policy.
  The host retains its app identity, no-backup rules and application theme.
- The USB provider is `com.karthi.adaptivelink.phonebox.usb`. The engine targets
  Adaptive Link's package and the embedded panel's fully qualified activity.
  Provider ownership validation and its test fixtures use the same identity.
- Home-screen mode names the embedded library's HomeAlias explicitly instead
  of deriving its class name from the host package.
- Phonebox pairing remains separate; neither library reads Adaptive Link's
  pairing records. Public deep links retain Phonebox's explicit pairing dialog.
- The standalone updater's check/apply/install entry points are disabled. Both
  halves must be updated together through this repository's build scripts.
- Native JavaScript bridge methods are retained by consumer ProGuard rules.
  The upstream license is also present in the combined APK's assets.
- Browser tests can use an installed Chrome through `PHONEBOX_TEST_CHROME`.
  The upstream demo runs only with fixtures, never the owner's account data.

The .NET build uses the explicit public NuGet source and repo-local caches.
`build-phonebox.sh` produces a self-contained Linux binary. The separate user
service and installer live outside this tree. No Phonebox setup script is run.

Upstream CSS and theme choices are intentionally preserved. The authored-color
guard excludes only `third_party/phonebox/`; Adaptive's own styles still use tokens.
Keep local adaptations small and review them when advancing the pinned revision.

Leaving the embedded panel (2026-12-04): upstream is a kiosk whose Back never
leaves. Embedded, Back on the first page with nothing open returns to
Adaptive Link (`onAndroidBack` answers `'leave'` instead of opening the page
overview), and a small "‹ Home" chip in the top corner, clear of the camera
cutout, does the same. Neither applies when the panel is the phone's home
screen (HomeAlias).
