# Vendored APK signing code

The modules in this directory are copied from
[adityatelange/sign-apk-py](https://github.com/adityatelange/sign-apk-py), which
is released into the public domain under the Unlicense (see `LICENSE`).

They implement APK Signature Scheme v2 and v3 signing in pure Python, including the
APK Signing Block and ZIP alignment handling. GXR Tools uses only the signing
and certificate-parsing parts. The upstream CLI and v4 sidecar support are
included for completeness.

No changes are made to the signing format. GXR Tools wraps these modules in
`gxr_tools/home_creator/signing.py`.
