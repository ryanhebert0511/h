#!/bin/sh
# Builds a-Shell's own `ocr` command for a Mac, from a-Shell's source at the
# commit the checks use: the same Swift function, on the same Apple text
# recognition the iPhone has. Mac only.
#
#   sh apple_ocr.sh FOLDER-WITH-UPSTREAM OUTPUT
set -eu
SOURCE="$1/ashell_src/repo/a-Shell/ExtraCommands.swift"
OUT="$2"
WORK="$(mktemp -d)"
{
  cat <<'SWIFT'
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import UniformTypeIdentifiers
import Vision

// What a-Shell's surroundings give the function.
let thread_stdout = stdout
let thread_stderr = stderr
func ios_getenv(_ name: String) -> UnsafeMutablePointer<CChar> { return getenv(name) }
func convertCArguments(argc: Int32, argv: UnsafeMutablePointer<UnsafeMutablePointer<Int8>?>?) -> [String]? {
    return (0..<Int(argc)).map { String(cString: argv![$0]!) }
}

SWIFT
  # From the function's first line up to the next command's.
  sed -n '/^@_cdecl("ocr_main")/,/^@_cdecl("play_main")/p' "$SOURCE" | sed '$d'
  echo 'exit(ocr(argc: CommandLine.argc, argv: CommandLine.unsafeArgv))'
} > "$WORK/main.swift"
grep -q 'VNRecognizeTextRequest' "$WORK/main.swift"
swiftc -O -suppress-warnings -o "$OUT" "$WORK/main.swift"
rm -rf "$WORK"
"$OUT" --help
