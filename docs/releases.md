# Server releases

Use [GitHub Releases](https://github.com/FR0NK3NST33N/blood-oath/releases) to find a published version and its assets. If none is listed, [build from source](../README.md#run-locally). Releases are experimental. Use disposable test accounts only.

## Choose an archive

The standalone server includes the authentication API, SQLite and PostgreSQL support. It runs without a Blood installation. The browser playground and client SDKs are available in the source repository.

| Host | Archive suffix |
| --- | --- |
| Linux x86-64, built on Ubuntu 24.04 | `linux-x86_64.tar.gz` |
| Linux arm64, built on Ubuntu 24.04 | `linux-arm64.tar.gz` |
| macOS 15+ on Apple Silicon | `macos-arm64.tar.gz` |

Download the archive and `SHA256SUMS` from the same release. Use an empty directory. Set the version without the leading `v` and select the correct platform. The following example uses Linux x86-64.

```sh
version=0.1.0
platform=linux-x86_64
name="blood-oath-$version-$platform"
awk -v file="$name.tar.gz" '$2 == file' SHA256SUMS | shasum -a 256 -c - &&
  tar -xzf "$name.tar.gz" &&
  "./$name/oath" --help
```

On Linux without `shasum`, replace `shasum -a 256 -c -` with `sha256sum -c -`. Stop if verification fails. The checksums check file integrity. The macOS build has no Apple Developer ID signature or notarization.

## Start the server

From the same directory, run the following command. Keep the working directory writable. The default SQLite database is `./oath.db`, outside the versioned folder.

```sh
"./$name/oath" serve
```

Expect a listener on `http://localhost:8787`. Try the [session walkthrough](../apps/server/README.md#test-a-session) in another terminal. To customize settings, copy the bundled `oath.example.json` to your working directory, edit it and pass the file to `serve --config`.

## Container image

For a release with a public container image, use its exact version from the release notes. Docker selects the Linux amd64 or arm64 image. This example keeps the port on host loopback and stores SQLite data in a named volume.

```sh
version=0.1.0
docker run --rm -p 127.0.0.1:8787:8787 \
  -v oath-data:/data "ghcr.io/fr0nk3nst33n/blood-oath:$version"
```

The standalone Docker volume is separate from Compose’s project-scoped volume. Reuse the same volume name across restarts. Stop the previous process before attaching another server to the database.

## Build a local release candidate

Run `mise run release` in a Git checkout with Python 3.12+, Node.js 22+, npm, Go 1.22+, Rust and Cargo, Docker and `shasum`. Mise supplies Blood and .NET. Use `mise run release -- --no-image` to skip Docker. The build exports **HEAD** into a temporary directory. Commit the changes you want to test first.

The command checks the SDK versions against the Blood package, smoke-tests the host executable and runs the example applications against packaged clients. With Docker it also checks readiness, exports a loadable image and packages the Linux executable when its platform differs from the host. Each run covers the available host and Docker platforms only.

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
