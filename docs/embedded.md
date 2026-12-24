# Install the Blood library

Use `blood pkg add` to bring Oath into your own project. This example creates a user in memory, reads the session and signs out. You need Git, [Blood 0.0.20 and its native build prerequisites](https://github.com/anomalyco/blood/blob/v0.0.20/README.md#get-started). You can leave the Oath server and Docker stopped.

> **Experimental** — Use disposable accounts only. Blood’s cryptography and TLS are unaudited.

## Create a project

From a directory outside the Oath repository, run

```sh
blood new hello
cd hello
```

Already have an app? Keep its name, entry point and existing dependencies. Merge the entries below into your manifest. For a workspace, put `grants` in `workspace.blood` and the dependencies in the app’s `package.blood`.

## Declare dependencies and permissions

Replace the new project’s `package.blood` with the following. Oath uses SQL, HTTP and TLS. SQLite provides the database for this example. Blood checks the permissions of the entire dependency graph during installation, even when your program only calls the session API.

```blood
Package {
    name: "hello"
    entry: "hello.main"
    deps: [
        Dep { name: "sql", source: .Blood, caps: [.Clock] }
        Dep { name: "sql.sqlite", source: .Blood, caps: [.Clock, .Fs, .Stdio] }
    ]
    grants: [
        Grant { via: ["sql.sqlite", "bsqlite"], caps: [.Clock, .Fs, .Stdio] }
        Grant { via: ["oath", "http"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Grant { via: ["oath", "http", "schedule"], caps: [.Clock] }
        Grant { via: ["oath", "http", "tls.io"], caps: [.Fs, .Net] }
        Grant { via: ["oath", "tls"], caps: [.Fs] }
    ]
}
```

If your app already declares `http` directly, omit the grant for `["oath", "http"]` and start the paths to `schedule` and `tls.io` at `"http"`. Keep the direct `http` dependency’s capabilities consistent with the [projects example](../examples/blood-api/package.blood).

## Install Oath

Run this in the app directory. The command pins a [tested revision](https://github.com/FR0NK3NST33N/blood-oath/commit/c0ba49630df481d065dd04ecfe743e43d4894e3f) and selects the library inside the repository.

```sh
blood pkg add github:FR0NK3NST33N/blood-oath@c0ba49630df481d065dd04ecfe743e43d4894e3f \
  --path packages/oath \
  --caps Clock,Fs,Net,Process,Random,Scheduler
```

Expect `pkg: added oath`. Commit both `package.blood` and `package.lock`. On another machine, run `blood pkg fetch` to restore the locked dependencies. To install a published release in a new project, replace the 40-character revision after `@` with an [existing Git tag](https://github.com/FR0NK3NST33N/blood-oath/tags). Keep the path and capabilities.

If you see `exceeds own caps ceiling`, check the `--caps` argument. For `authority approval required`, review the paths Blood prints against your dependency graph and update your grants before retrying.

## Run your first session

Replace `main.blood` with this program. Change the namespace if you chose another project name.

```blood
namespace hello

pub fn main() fails { oath.Error, sql.Error, std.sys.IoError } {
    provide { std.sys.Host, sql.sqlite.Memory } {
        oath.install()?
        let login = oath.sign_up("Ada", "ada@example.org", "example passphrase")?
        if oath.get_session(login.token)? is .Some(session) {
            std.sys.Stdio.write_out("Hello, ${session.user.name}\n")?
        }
        oath.sign_out(login.token)?
        if oath.get_session(login.token)? is .None {
            std.sys.Stdio.write_out("Signed out\n")?
        }
    }
}
```

Run `blood run`. You should see the following lines. The database disappears on exit, so you can run the example repeatedly.

```text
Hello, Ada
Signed out
```

## Test session revocation

Save this as `main_tests.blood` beside `main.blood`.

```blood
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

Run `blood test --engine native`. Expect one passing test. The second lookup checks that the original token no longer grants access.

## Next steps

- [Use persistent SQLite or PostgreSQL](storage.md#embedded-blood-applications) for data that survives restarts.
- [Mount the HTTP routes](../README.md#embed-oath-in-a-blood-service) to authenticate browser requests.
- [Explore the library API](../README.md#library-api) for sign-in, password changes and session management.
