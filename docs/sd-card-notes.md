# SD card notes (R36S / ArkOS)

## macOS can't write the EASYROMS partition

On many ArkOS cards the EASYROMS partition is NTFS. macOS mounts NTFS
read-only, so copying project files from a Mac fails. Use Linux (the `ntfs3`
driver writes fine) or Windows.

## The card shows up, but none of its partitions do

Symptoms on Linux: `lsblk` lists the card (for example `sdb  58.3G`) with no
`sdb1`/`sdb2`/`sdb3`, nothing mounts, and `fdisk -l` prints no partition
table.

One cause we ran into: sector 0, which must hold a *protective MBR* (ending in
`55 aa`), had been overwritten with a GPT header whose "last sector" was 0, as
if some tool had tried to repair the partition table while the card reader
reported a size of 0. The real partition table in sector 1 was intact, but
Linux (and the console's bootloader) won't read a GPT without the protective
MBR.

Check (read-only):

```sh
sudo fdisk -l /dev/sdX
sudo dd if=/dev/sdX bs=512 count=2 status=none | xxd | head -40
```

If sector 0 starts with `EFI PART` instead of ending in `55aa`, and sector 1
also starts with `EFI PART`:

1. Back up the start of the card first:
   `sudo dd if=/dev/sdX of=card-start.img bs=512 count=34`
2. Optionally test the repair on a copy: create a sparse file of the card's
   exact size (`truncate -s <bytes> test.img`), write the backup into it
   (`dd if=card-start.img of=test.img conv=notrunc`), and run
   `sgdisk -e test.img` then `sgdisk -v test.img`.
3. Repair the card: `sudo sgdisk -e /dev/sdX && sudo partprobe /dev/sdX`

`sgdisk -e` writes a fresh protective MBR and moves the backup GPT to the
real end of the card. It doesn't touch partition contents. Double-check the
device name: running it on the wrong disk is dangerous.
