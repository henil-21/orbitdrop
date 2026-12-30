import base64
import hashlib
import os
import zlib

DEFAULT_CHUNK_SIZE = 1200


def compute_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def compute_crc32(data_str: str) -> str:
    return f"{zlib.crc32(data_str.encode('ascii')) & 0xFFFFFFFF:08x}"


def encode_file_to_packets(file_path: str, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    with open(file_path, "rb") as f:
        raw_bytes = f.read()

    file_size = len(raw_bytes)
    sha256_hash = compute_sha256(raw_bytes)
    file_id = sha256_hash[:6]
    filename = os.path.basename(file_path).replace("|", "_")

    b64_data = base64.b64encode(raw_bytes).decode("ascii")
    chunks = [b64_data[i : i + chunk_size] for i in range(0, len(b64_data), chunk_size)]
    if not chunks:
        chunks = [""]

    total_packets = len(chunks)
    packets = [f"META|{file_id}|{total_packets}|{file_size}|{sha256_hash}|{filename}"]

    for idx, chunk in enumerate(chunks, start=1):
        crc = compute_crc32(chunk)
        packets.append(f"DATA|{file_id}|{idx}|{total_packets}|{crc}|{chunk}")

    return packets


def parse_packet(packet_str: str) -> dict | None:
    parts = packet_str.split("|", 5)
    if len(parts) < 6:
        return None

    pkt_type = parts[0]

    if pkt_type == "META":
        _, file_id, total_str, size_str, sha256_hash, filename = parts
        try:
            return {
                "type": "META",
                "file_id": file_id,
                "total_packets": int(total_str),
                "file_size": int(size_str),
                "sha256": sha256_hash,
                "filename": filename,
            }
        except ValueError:
            return None

    if pkt_type == "DATA":
        _, file_id, idx_str, total_str, crc_received, payload = parts
        if compute_crc32(payload) != crc_received:
            return None
        try:
            return {
                "type": "DATA",
                "file_id": file_id,
                "index": int(idx_str),
                "total_packets": int(total_str),
                "payload": payload,
            }
        except ValueError:
            return None

    return None


def reassemble_file(meta: dict, received_chunks: dict[int, str], output_dir: str = ".") -> tuple[bool, str, str]:
    total = meta["total_packets"]
    if len(received_chunks) != total:
        missing = [i for i in range(1, total + 1) if i not in received_chunks]
        return False, "", f"Missing {len(missing)} packets: {missing[:10]}"

    ordered_b64 = "".join(received_chunks[i] for i in range(1, total + 1))
    try:
        raw_bytes = base64.b64decode(ordered_b64)
    except Exception as e:
        return False, "", f"Base64 error: {e}"

    actual_hash = compute_sha256(raw_bytes)
    if actual_hash != meta["sha256"]:
        return False, "", f"SHA-256 mismatch: expected {meta['sha256'][:12]}, got {actual_hash[:12]}"

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"received_{meta['filename']}")
    with open(output_path, "wb") as f:
        f.write(raw_bytes)

    return True, output_path, f"Verified! Saved to {output_path} ({len(raw_bytes)} bytes)"