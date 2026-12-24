# Server releases

[Run from source](../README.md#run-locally) to try Oath today. For prebuilt servers, check [GitHub Releases](https://github.com/FR0NK3NST33N/blood-oath/releases). The steps below apply once a release lists downloads.

> **Experimental** — Use disposable accounts only. Keep Oath out of production.

## Choose an archive

Download **one archive** and **`SHA256SUMS`** from the same release into an empty directory. The server includes SQLite and PostgreSQL support. You don’t need Blood installed.

| System | Filename ends in |
| --- | --- |
| Linux x86-64 | `linux-x86_64.tar.gz` |
| Linux arm64 | `linux-arm64.tar.gz` |
| macOS 15+ on Apple Silicon | `macos-arm64.tar.gz` |

<details>
<summary>Platform requirements</summary>

Linux builds target Ubuntu 24.04. The macOS binary has no Apple Developer ID signature or notarization. For other environments, [build from source](../README.md#install-blood-for-native-development).

</details>

## Verify the download

In the download directory, run the command for your platform.

```sh Linux
sha256sum --ignore-missing -c SHA256SUMS
```

```sh macOS
shasum -a 256 --ignore-missing -c SHA256SUMS
```

Continue only if **your archive’s filename** appears with `OK`. The command skips other platforms’ files.

## Start the server

```sh Extract and start
tar -xzf blood-oath-*.tar.gz &&
  ./blood-oath-*/oath serve
```

Leave the server running. In a second terminal, check that it can read the database.

```sh Check readiness
curl -i http://localhost:8787/readyz
```

**HTTP 204** means you can [create a test session](../apps/server/README.md#test-a-session). Press Ctrl-C to stop the server. Accounts stay in `./oath.db` in the directory where you started it.

<details>
<summary>Use a custom configuration</summary>

Stop the server. Copy the bundled example, then [edit the settings](../apps/server/README.md#configuration).

```sh Copy the example
cp -n blood-oath-*/oath.example.json oath.json
```

```sh Start with your settings
./blood-oath-*/oath serve --config oath.json
```

</details>

## Container image

If the release lists a public image, replace `VERSION` with its exact tag. Docker selects Linux amd64 or arm64.

```sh Docker
docker run --rm -p 127.0.0.1:8787:8787 \
  -v oath-data:/data \
  ghcr.io/fr0nk3nst33n/blood-oath:VERSION
```

Reuse `oath-data` to keep your accounts across restarts. [Docker Compose](../apps/server/README.md#docker-compose) uses a separate volume. Run only one server per SQLite database.

## Build a local release candidate

Start with [native setup](../README.md#install-blood-for-native-development). Install Python 3.12+, Node.js 22+, npm, Go 1.22+, Rust and Cargo, the .NET 10 SDK, Docker and `shasum`. The build exports **HEAD** into a temporary directory. Commit the changes you want to test first.

```sh
python3 -B scripts/release.py
```

Add `--no-image` to skip Docker. The command checks the SDK versions against the Blood package, smoke-tests the host executable and runs the example applications against packaged clients. With Docker it also checks readiness, exports a loadable image and packages the Linux executable when its platform differs from the host. Each run covers the available host and Docker platforms only.

The command prints a directory under `dist/` after all checks pass. It creates a local Docker tag when enabled. It never pushes packages, images or Git tags. The checks are repeatable, but toolchain and dependency differences can change artifact bytes.

From that directory, verify the files and record the path for your application. The manifest lists the commit, platform and optional image tag.

```sh
shasum -a 256 -c SHA256SUMS
cat release.json
candidate="$PWD"
```

For a Docker build, run `docker load -i "$candidate"/blood-oath-0.1.0-image-linux-*.tar.gz` and use the loaded tag in the container command above. For a native build, use the matching server archive above.

### Try a packaged SDK

Run the relevant command from your own project in the same shell. These examples use version 0.1.0.

```sh
# TypeScript
npm install "$candidate/blood-oath-0.1.0.tgz"

# ASP.NET Core
dotnet add package BloodOath --version 0.1.0 --source "$candidate"

# Rust
mkdir -p vendor
tar -xzf "$candidate/blood-oath-0.1.0.crate" -C vendor
cargo add blood-oath --path vendor/blood-oath-0.1.0

# Go, using a local module proxy for the unpublished version
proxy=$(mktemp -d)
tar -xzf "$candidate/blood-oath-go-0.1.0.tar.gz" -C "$proxy"
module=github.com/FR0NK3NST33N/blood-oath/clients/go
GOPROXY="file://$proxy" GONOPROXY=none GONOSUMDB="$module" go get "$module@v0.1.0"
```

Keep the local dependencies available while testing. A public Go module release would need the repository tag `clients/go/v0.1.0`.
