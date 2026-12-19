# Movies47 emulator checks

Public, manually dispatched Android fixture tests on standard GitHub-hosted Ubuntu runners. This repository contains only the runner harness. Application source, provider credentials, customer data and release signing keys stay outside it.

The application is compiled privately. A matching ephemeral-debug-signed application/test APK pair is temporarily transported in an **unpublished QA draft release**, with a fixed SHA-256 digest. The workflow verifies the digest, checks every archive path against a small allowlist, generates synthetic video on the runner and runs the already compiled assertions. It never builds or publishes an app release. No personal GitHub token is stored in Actions; the runner uses its own repository-scoped `github.token`.

## Devices

| Target | System image | Hardware/input |
| --- | --- | --- |
| `tv` | `system-images;android-36;android-tv;x86_64` | `tv_1080p`, TV remote |
| `mobile` | `system-images;android-35;default;x86_64` | `pixel_2`, touch |
| `tablet` | `system-images;android-35;default;x86_64` | Touch, 1280×800 viewport |

The TV image matches the existing native TV regression environment. A phone image is not substituted for remote-navigation assertions. Each job uses an isolated emulator, a localhost fixture service and no customer playlists. The default suite uses synthetic media only. An explicit `public-iptv` suite is available for the user-requested public IPTV-org playlist, with compiled opt-in import/cache/playback checks. It never contains provider accounts or bypasses unavailable/blocked sources. Focused checks cover profiles and detail loading; TV also runs the compiled cache checks. These fixtures do not certify physical-device UHD decoding.

## Running

Use the project's `scripts/dispatch_public_validation.py` through `scripts/with_test_github.py`. The dispatcher stages the compiled bundle, creates an unpublished QA draft and dispatches `native-emulators.yml`. Select `all`, `tv`, `mobile` or `tablet`; there is no push, pull-request or scheduled test trigger.

Results are attached to that same unpublished QA draft under target-specific filenames. The workflow removes the input after all device jobs finish. Download the results for the private QA record, then delete the QA draft and tag. The job logs remain available in Actions. Never publish a QA draft or attach it to a customer-facing release.

Only standard `ubuntu-24.04` runners are used, with two device jobs at most in parallel and a 20-minute job limit. No paid larger runner or billing setting is enabled. GitHub documents that standard hosted runners in public repositories are free independently of the included private-repository compute allowance: [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions). This harness uses no Actions caches or artifact uploads.
