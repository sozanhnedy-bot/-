#!/usr/bin/env bash
# Both proofs in one emulator session, and one failing never hides the other: the guards first,
# then a sample for every candidate voice.
set -uo pipefail
bash .github/scripts/voice_guard_probe.sh
guards=$?
bash .github/scripts/voice_samples_probe.sh
samples=$?
echo "guards exit=$guards samples exit=$samples"
[ "$guards" -eq 0 ] || echo "::error::the call guards did not all fire"
[ "$samples" -eq 0 ] || echo "::error::not one voice sample rendered"
[ "$guards" -eq 0 ] && [ "$samples" -eq 0 ]
