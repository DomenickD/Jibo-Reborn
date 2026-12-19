# Jibo Reborn | December 18, 2026

## Backup verification

The following folders contain the verified set. Earlier attempts failed.

- PC — `C:\Users\Domenick Dobbs\Jibo-Backups\robot-b3212d0a\2026-12-18_20-51-16Z`
- External — `D:\jibo_20261218\2026-12-18_20-51-16Z`

Both sets passed the original SHA-256 checks. The external set and partition manifests were byte-for-byte matches with the originals. Total image size was 15,757,965,824 bytes. No restore was performed. The six images do not include the hidden boot areas or partition table.

| Partition | SHA-256 of verified image |
|---|---|
| rootfsA | 25e63b15dc948926ebbeb489fa9294ef366b0d0a0b616ff7c4394f2abb802183 |
| rootfsB | 48a2bf60756203ee26ff3bb8677eb9c7dd59b0c48244d317aba9446325d67ff1 |
| recovery | 8565a714dca840f8652c5bae9249ab05f5fb5a4f9f13fbe23304b10f68252da2 |
| services | 2eebe785fde5b0e4554a8ef653303aa40fdbd9f94a243164d1207467b274d653 |
| var | b45c5d32d8b27a9f6e11330ac9bdcf9134859b9531a345a97d9b76826f2bdb1a |
| skills | 25068198c04f96c144a7b540fc9a5247b6722f27d70afb34b0ca74f85d090787 |

## Connection status

Jibo answered at 192.168.1.128. His MAC matched. BEacon did not respond. No 5x1 installation or physical pairing was performed.

The Ollama private inbound rule allows TCP 11434 for ollama.exe on Wi-Fi 2 from 192.168.1.128 only. The two public inbound rules are disabled. The IP restriction follows the address, so reserve this address for Jibo and 192.168.1.25 for the PC on the router if available. Keep backups private.

For a future 5x1 installation with BEacon available, the intended Agent Mode provider is Ollama, endpoint `http://192.168.1.25:11434`, model `qwen3:4b-instruct`. These settings were tested from the PC only. The usual hosted configuration still sends audio to BEefy for transcription.

The full BEefy server was not started. Its original build flagged NuGet advisories. The PC simulator uses an independent Sherpa recognizer with the same English Zipformer model. Synthetic input, Qwen response and Windows speech synthesis passed. A robot speech connection would still require compatible enrollment and local speech routing.
