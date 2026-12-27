#!/bin/bash
set -eu
OUT='C:\cluster\voice-improve\state\tg.token.dpapi'
PS='$ErrorActionPreference="Stop"; $ProgressPreference="SilentlyContinue"; Add-Type -AssemblyName System.Security; $t=[Console]::In.ReadLine(); if (-not $t) { throw "empty input" };
$b=[Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes($t.Trim()),$null,"CurrentUser"); [IO.File]::WriteAllBytes("__OUT__",$b); "blob written: __OUT__ (" + $b.Length + " bytes)"'
if [ "${VI_TOKEN_TEST:-}" = 1 ]; then OUT='C:\cluster\voice-improve\state\tg.token.test.dpapi'; fi
ENC=$(printf '%s' "${PS//__OUT__/$OUT}" | iconv -f UTF-8 -t UTF-16LE | base64)
if [ "${VI_TOKEN_TEST:-}" = 1 ]; then
  printf 'dummy-not-a-token\n' | ssh pc "powershell -NoProfile -NonInteractive -EncodedCommand $ENC"
else
  security find-generic-password -s telegram-bot-token -w | ssh pc "powershell -NoProfile -NonInteractive -EncodedCommand $ENC"
fi
