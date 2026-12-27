for n in audio8 voxmel tontaube; do bash /mnt/c/cluster/oldproj_dl_$n.sh > /mnt/c/cluster/newtts_dl_$n.log 2>&1 & done
wait
