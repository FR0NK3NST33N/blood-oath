# Install the Blood library

Create a test account, read its session and sign out. SQLite runs in memory, so each run starts fresh.

You need Git and [Blood 0.0.20 with its native build tools](https://github.com/anomalyco/blood/blob/v0.0.20/README.md#get-started).

> **Experimental** — Blood’s cryptography and TLS are unaudited. Use disposable accounts only.

## Create a project

Start outside the Oath repository. [Skip this step for an existing app.](#declare-dependencies-and-permissions)

```sh
blood new hello
cd hello
```

## Declare dependencies and permissions

Replace the new project’s `package.blood`. Blood checks permissions for every dependency, including HTTP and TLS, even for this local example.

<details>
<summary>Adding Oath to an existing app?</summary>

Keep your app’s name, entry point and dependencies. Merge the `deps` and `grants` below. In a workspace, put `grants` in `workspace.blood` and `deps` in the app’s `package.blood`.

If you [declare `http` directly](../examples/blood-api/package.blood), replace the three grants starting with `["oath", "http"]` with these two. Keep the SQLite and TLS grants.

```blood
Grant { via: ["http", "schedule"], caps: [.Clock] }
Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
```

</details>

```blood package.blood
Package {
    name: "hello"
    entry: "hello.main"
    deps: [
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
    ]
    grants: [
        Grant { via: ["sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Stdio] }
        Grant {
            via: ["oath", "http"]
            caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]
        }
        Grant { via: ["oath", "http", "schedule"], caps: [.Clock] }
        Grant { via: ["oath", "http", "tls.io"], caps: [.Fs, .Net] }
        Grant { via: ["oath", "tls"], caps: [.Fs] }
    ]
}
```

## Install Oath

From the directory containing `package.blood`, install this [tested revision](https://github.com/FR0NK3NST33N/blood-oath/commit/90aa28dfc0daf53533cf87da987b9fa5e2158208).

```sh
blood pkg add github:FR0NK3NST33N/blood-oath@90aa28dfc0daf53533cf87da987b9fa5e2158208 \
  --path packages/oath \
  --caps Clock,Fs,Net,Process,Random,Scheduler
```

Look for `pkg: added oath`, then commit `package.blood` and `package.lock`. On a new checkout, run `blood pkg fetch`.

<details>
<summary>Installation failed?</summary>

- **`exceeds own caps ceiling`** — Check that you copied the full `--caps` argument.
- **`authority approval required`** — Compare the dependency paths Blood prints with your `grants`. Review any missing permissions before retrying.

</details>

## Run your first session

Replace `main.blood`. If you chose a different project name, update `namespace hello` in both files below.

```blood main.blood
namespace hello

pub fn main() fails { oath.Error, sql.Error, std.sys.IoError } {
    provide { std.sys.Host, sql.sqlite.Memory } {
        oath.install()?
        let login = oath.sign_up("Ada", "ada@example.org", "example passphrase")?

        let .Some(session) = oath.get_session(login.token)? else {
            fail oath.Error.InvalidSession
        }
        std.sys.Stdio.write_out("Hello, ${session.user.name}\n")?

        oath.sign_out(login.token)?
        std.sys.Stdio.write_out("Signed out\n")?
    }
}
```

```sh
blood run
```

```text Output
Hello, Ada
Signed out
```

## Test session revocation

Save this test beside `main.blood`. It checks that the same token works before sign-out and fails afterward.

```blood main_tests.blood
namespace hello

test "sign-out revokes the session" {
    provide { std.sys.Clock.Test, std.sys.Random.Live, sql.sqlite.Memory } {
        oath.install()?
        let login = oath.sign_up("Ada", "ada@example.org", "example passphrase")?

        assert oath.get_session(login.token)?.is_some()
        oath.sign_out(login.token)?
        assert oath.get_session(login.token)?.is_none()
    }
}
```

```sh
blood test --engine native
```

Expect one passing test.

## Next steps

- [Persist accounts in SQLite or PostgreSQL](storage.md#embedded-blood-applications)
- [Protect HTTP routes](../README.md#embed-oath-in-a-blood-service)
- [Explore the library API](../README.md#library-api)
