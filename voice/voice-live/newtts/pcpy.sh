#!/bin/bash
f="$1"; shift; n=$(basename "$f")
scp -q "$f" pc:C:/cluster/zref/$n || exit 1
printf '#!/bin/bash\nsource ~/tts/bin/activate\npython /mnt/c/cluster/zref/%s "$@" 2>&1 | grep -v -i -E "warn|available_backends"\n' "$n" > /tmp/run_$n.sh
scp -q /tmp/run_$n.sh pc:C:/cluster/zref/run_$n.sh
ssh pc "wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/cluster/zref/run_$n.sh $*" 2>&1 | tr -d '\0\r'
