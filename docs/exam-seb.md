# Safe Exam Browser settings for the offline website

For exam IT preparing the [offline Python website ZIP](exam-site-zip.md) in Safe Exam Browser (SEB) on Windows,
macOS or iOS. CTM Assessment ships no `.seb` file: the exam office makes its own configuration with these settings
and runs the manual check below before the first exam.

## Server

- Extract the ZIP into its own directory on the exam web server and serve it at one fixed host name for the whole
  exam. Browser answers belong to that origin, so do not mix a host name and an IP address or redeploy during the
  exam.
- **Preferred:** HTTPS with a certificate every exam machine trusts, and the headers in
  [Serving an offline exam site](exam-server.md#http-contract) on every response, including errors. The bundled
  `serve.py` sends them:

  ```sh
  python3 serve.py /srv/exam/python --bind 0.0.0.0 --port 8443 --cert /etc/ssl/exam.crt --key /etc/ssl/private/exam.key
  ```

  Keep both TLS files outside `/srv/exam/python`: every regular file below the served directory is public. The
  bundled server refuses to start when the private key resolves inside that directory.
  This gives a secure, cross-origin-isolated page: Run, cooperative Stop and `input()` work.
- **Degraded:** plain HTTP on the LAN. Run works and Stop restarts Python (variables are reset). `input()` is not
  available; the page says so.
- Nothing on the page needs the internet. Only the exam server should appear in the network log.
- **One candidate, one fresh browser profile.** The page saves each candidate's code and answers in the browser of the
  machine and shows them again after a reload. Two candidates must never use the same browser profile one after the
  other: each logs in under their own name, or the machine is wiped between them. On a shared iPad that means turning on SEB's setting that clears the browser session (the website data) when an exam ends, or resetting the device between candidates. A shared profile that is not wiped
  shows the previous candidate's code and answers to the next one.

## SEB configuration

| Setting | Value |
|---|---|
| Start URL | The site's `index.html` on the exam server (for example `https://exam.example.org/python/`) |
| URL filter | Allow only the exam server's origin (scheme, host and port of the start URL). The site loads nothing from elsewhere |
| Embedded content | The site opens as its own top-level window, not inside a frame of another exam system. A frame inside another page loses cross-origin isolation |
| JavaScript, WebAssembly, Web Workers | Enabled (Python runs in a worker) |
| Service workers | Not needed; the exam path works with them blocked |
| `blob:` and `data:` URLs | Allowed for the exam server's pages (exports and plots use them) |
| Browser data | **Every candidate starts with a fresh browser profile**: the candidate logs in under their own name on the machine, or the machine is wiped before the next candidate (on a shared iPad: SEB's clear-session setting, or a device reset). Answers are saved in the browser, so the next person on the same profile would see the previous candidate's code and answers in the editors. Do not clear browsing data during a candidate's sitting: the saved answers are lost |
| Clipboard | SEB's internal or private clipboard, so text copied from the site can be pasted into the exam answer window |
| Downloads and uploads | Off, unless the exam office decides that answers are handed in as files |
| Reload | Allowed (answers are saved in the browser and restored) |
| Quit | The exam office's usual quit link or password |

Windows SEB uses Chromium (CEF). CI tests the Chromium releases matching CEF branches 139 and 147, and WebKit on
macOS 15 as a stand-in for SEB on macOS and iOS. Those tests are engine checks, not SEB certification.

## Manual check (AC, before the first exam)

Run on **Windows, macOS and iOS** with the final `.seb` settings, the internet unavailable, once against a plain
LAN server and once against the HTTPS server with headers. Record the results in the table at the end.

1. Open the start URL. Open **Python**, **Second window** and **Exercises** from the navigation bar. Type in an
   editor; reload; the text is restored and nothing runs by itself.
2. Run `print(6 * 7)` twice.
3. Run `while True: pass`, select **Stop**, then run `print("after stop")`. The page stays responsive. On plain
   HTTP, a notice says the variables were reset.
   CI checks the same for Playwright WebKit on plain HTTP (`tools/p13-webkit-stop.mjs`, job `seb-engine-profile`):
   eight Stops across a numpy loop of short calls, a loop that catches `KeyboardInterrupt`, `while True: pass` and a numpy loop of longer calls; after each, the
   browser's CPU must be idle again within eight seconds of the new worker being ready (after one warm-up Run and Stop, which is judged the same way), and the next Run must work. For the numpy loop of longer calls the limit is 20 seconds. After Stop, WebKit can keep running the old worker until Python next looks at the interrupt buffer, and in a loop of numpy calls that is about once every 50 calls. So a program that loops over long calculations can keep running for about fifty times the length of one call after a candidate presses Stop: on the CI runner about 3 to 4 seconds for the check's loop of calls of 0.15 to 0.2 seconds, and 16 to 19 seconds for an older, larger loop with calls of about a third of a second. The machine can feel slow for that time. The measured time of every Stop is logged. A control run without the self-stop probe did not
   show a leak on the CI runner, so this check does not prove it would catch the leak. The manual check is still needed for real Safari
   and SEB.
4. Run `name = input("Name: "); print(name)`. On HTTPS, enter a value with non-ASCII letters, then stop a second
   waiting prompt. On plain HTTP, the page explains that input is not available.
5. On **Second window**, run `import numpy as np; print(np.array([20, 22]).sum())`.
6. On **Exercises**, answer `1` in the first exercise and `3.14` in the second, and select **Check** on each: both
   are correct. Select **Check** on the Python exercise without changes: it reports failing tests. This only
   shows that the checkers run offline in this browser; their verdicts are practice feedback, not exam evidence
   (see [What is and is not tamper-proof](exam-site-zip.md#what-is-and-is-not-tamper-proof)).
7. Copy code and output, open **Export my answers**, select **Copy all** and paste into the real exam answer field
   in the configured SEB window.
8. Quit SEB with the configured quit method.
9. Start the next candidate's session the way the exam rooms do it (own login, or a wiped machine) and open the start
   URL again: all editors are empty and none of the previous candidate's code or answers is shown.

| Platform | OS and device | SEB version | Server mode | ZIP SHA-256 | Steps passed | Notes |
|---|---|---|---|---|---|---|
| Windows | | | plain HTTP | | | |
| Windows | | | HTTPS + headers | | | |
| macOS | | | plain HTTP | | | |
| macOS | | | HTTPS + headers | | | |
| iOS | | | plain HTTP | | | |
| iOS | | | HTTPS + headers | | | |
