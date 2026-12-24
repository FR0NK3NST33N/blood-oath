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
