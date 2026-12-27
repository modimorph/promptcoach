source ~/tts/bin/activate
cd /mnt/c/cluster/ft; python ft_prep.py rec_test data_test --val-blocks 1 2>&1 | grep -v -i warn | tail -5
voxcpm validate --manifest data_test/train.jsonl 2>&1 | tail -12
head -c 400 data_test/train.jsonl
