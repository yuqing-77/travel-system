#!/usr/bin/env python3
"""
huffman_compression.py
纯手写哈夫曼无损压缩算法。
- 哈夫曼树构建（手写最小堆）
- 文本编码（压缩）为 bytes
- 二进制解码（解压）还原文本
- 零第三方库依赖
"""

import struct


# ==================== 手写最小堆（用于哈夫曼树构建） ====================

class HuffmanMinHeap:
    """通用最小堆，用于哈夫曼树构建"""

    def __init__(self):
        self.heap = []

    def _swap(self, i, j):
        self.heap[i], self.heap[j] = self.heap[j], self.heap[i]

    def _sift_up(self, idx):
        while idx > 0:
            parent = (idx - 1) // 2
            if self.heap[idx][0] < self.heap[parent][0]:
                self._swap(idx, parent)
                idx = parent
            else:
                break

    def _sift_down(self, idx):
        n = len(self.heap)
        while True:
            left = 2 * idx + 1
            right = 2 * idx + 2
            smallest = idx
            if left < n and self.heap[left][0] < self.heap[smallest][0]:
                smallest = left
            if right < n and self.heap[right][0] < self.heap[smallest][0]:
                smallest = right
            if smallest != idx:
                self._swap(idx, smallest)
                idx = smallest
            else:
                break

    def push(self, item, priority):
        self.heap.append((priority, item))
        self._sift_up(len(self.heap) - 1)

    def pop(self):
        if not self.heap:
            return None
        if len(self.heap) == 1:
            return self.heap.pop()
        top = self.heap[0]
        self.heap[0] = self.heap.pop()
        self._sift_down(0)
        return top

    def size(self):
        return len(self.heap)


# ==================== 哈夫曼树节点 ====================

class HuffmanNode:
    def __init__(self, byte_val=None, freq=0, left=None, right=None):
        self.byte_val = byte_val  # 叶子节点存储的字节值 (0-255)，内部节点为 None
        self.freq = freq
        self.left = left
        self.right = right

    def is_leaf(self):
        return self.byte_val is not None


# ==================== 构建哈夫曼树 ====================

def _build_frequency_table(data_bytes):
    """统计字节频率"""
    freq = {}
    for b in data_bytes:
        freq[b] = freq.get(b, 0) + 1
    return freq


def build_huffman_tree(freq_table):
    """
    用手写最小堆构建哈夫曼树。
    返回根节点。
    """
    if not freq_table:
        return None

    heap = HuffmanMinHeap()
    for byte_val, count in freq_table.items():
        node = HuffmanNode(byte_val=byte_val, freq=count)
        heap.push(node, count)

    # 特殊情况：只有一个字节值
    if heap.size() == 1:
        priority, node = heap.pop()
        parent = HuffmanNode(freq=priority, left=node, right=None)
        heap.push(parent, priority)

    while heap.size() > 1:
        pri1, left = heap.pop()
        pri2, right = heap.pop()
        merged = HuffmanNode(freq=pri1 + pri2, left=left, right=right)
        heap.push(merged, pri1 + pri2)

    if heap.size() == 0:
        return None
    _, root = heap.pop()
    return root


# ==================== 生成编码表 ====================

def _generate_codes(root):
    """DFS 递归遍历哈夫曼树，生成每个字节的编码（比特串字符串）"""
    codes = {}

    def dfs(node, code_bits):
        if node is None:
            return
        if node.is_leaf():
            codes[node.byte_val] = "".join(code_bits) if code_bits else "0"
            return
        if node.left:
            code_bits.append("0")
            dfs(node.left, code_bits)
            code_bits.pop()
        if node.right:
            code_bits.append("1")
            dfs(node.right, code_bits)
            code_bits.pop()

    dfs(root, [])
    return codes


# ==================== 编码（压缩） ====================

def _bits_to_bytes(bit_string):
    """将比特串转为 bytes，末尾填充 0 到 8 位对齐"""
    padding = (8 - len(bit_string) % 8) % 8
    bit_string += "0" * padding
    result = bytearray()
    for i in range(0, len(bit_string), 8):
        byte = 0
        for j in range(8):
            if bit_string[i + j] == "1":
                byte |= (1 << (7 - j))
        result.append(byte)
    return bytes(result), padding


def _bytes_to_bits(data_bytes, padding_bits):
    """将 bytes 还原为比特串"""
    bits = []
    for byte in data_bytes:
        for j in range(7, -1, -1):
            bits.append("1" if (byte >> j) & 1 else "0")
    if padding_bits > 0:
        bits = bits[:-padding_bits]
    return "".join(bits)


def huffman_encode(text):
    """
    对文本进行哈夫曼编码（压缩）。
    返回: (compressed_bytes, original_size, compressed_size)
    """
    if not text:
        return b"", 0, 0

    data_bytes = text.encode("utf-8")
    freq_table = _build_frequency_table(data_bytes)

    if len(freq_table) == 0:
        return b"", 0, 0

    root = build_huffman_tree(freq_table)
    codes = _generate_codes(root)

    # 构建比特串
    bit_string_parts = []
    for b in data_bytes:
        bit_string_parts.append(codes[b])
    bit_string = "".join(bit_string_parts)

    # 转为 bytes
    compressed_data, padding = _bits_to_bytes(bit_string)

    # === 构建完整的压缩文件头 ===
    # 格式: [1B unique_count] [unique_count * (1B byte_val + 4B freq)] [4B original_len] [1B padding] [compressed_data]
    header = bytearray()
    header.append(len(freq_table))  # 唯一字节数

    for byte_val, count in freq_table.items():
        header.append(byte_val)
        header.extend(struct.pack(">I", count))  # 4 字节大端频率

    header.extend(struct.pack(">I", len(data_bytes)))  # 原始长度
    header.append(padding)  # 填充位数

    full_compressed = bytes(header) + compressed_data
    return full_compressed, len(data_bytes), len(full_compressed)


# ==================== 解码（解压） ====================

def huffman_decode(compressed_bytes):
    """
    对哈夫曼编码的 bytes 进行解码（解压）。
    返回: 原始文本字符串
    """
    if not compressed_bytes:
        return ""

    pos = 0
    # 读取唯一字节数
    unique_count = compressed_bytes[pos]
    pos += 1

    if unique_count == 0:
        return ""

    # 读取频率表
    freq_table = {}
    for _ in range(unique_count):
        byte_val = compressed_bytes[pos]
        pos += 1
        count = struct.unpack(">I", compressed_bytes[pos:pos + 4])[0]
        pos += 4
        freq_table[byte_val] = count

    # 读取原始长度
    original_len = struct.unpack(">I", compressed_bytes[pos:pos + 4])[0]
    pos += 4

    # 读取填充位数
    padding_bits = compressed_bytes[pos]
    pos += 1

    # 读取压缩数据
    compressed_data = compressed_bytes[pos:]

    # 重建哈夫曼树
    root = build_huffman_tree(freq_table)
    if root is None:
        return ""

    # 处理单字符情况
    if root.is_leaf():
        decoded_bytes = bytes([root.byte_val] * original_len)
        return decoded_bytes.decode("utf-8")

    # 将压缩数据转为比特串
    bit_string = _bytes_to_bits(compressed_data, padding_bits)

    # 按哈夫曼树解码
    decoded = bytearray()
    node = root
    for bit in bit_string:
        if bit == "0":
            node = node.left
        else:
            node = node.right
        if node is None:
            break
        if node.is_leaf():
            decoded.append(node.byte_val)
            node = root
            if len(decoded) >= original_len:
                break

    return bytes(decoded).decode("utf-8")


# ==================== 便捷函数 ====================

def compression_stats(text):
    """计算文本的压缩统计数据"""
    compressed, orig_size, comp_size = huffman_encode(text)
    if orig_size == 0:
        return {"original_bytes": 0, "compressed_bytes": 0, "ratio": 0.0, "saved_percent": 0.0}
    ratio = comp_size / orig_size
    return {
        "original_bytes": orig_size,
        "compressed_bytes": comp_size,
        "ratio": round(ratio, 4),
        "saved_percent": round((1 - ratio) * 100, 2),
    }


# ==================== 测试入口 ====================

if __name__ == "__main__":
    # 模拟一篇旅游日记
    diary = """
    2026年5月24日 晴
    今天来到了北京邮电大学沙河校区参观。校园环境优美，建筑风格现代简约。
    第一站参观了人工智能学院的教学楼，感受到了浓厚的学术氛围。
    中午在北航沙河校区的东区食堂用餐，点了红烧肉和西红柿炒蛋，味道非常好。
    下午漫步在校园的林荫道上，参观了图书馆和体育馆。
    傍晚时分，在雁北园的学生公寓附近散步，夕阳的余晖洒在教学楼上，美不胜收。
    沙河校区的咖啡店很多，库迪咖啡和瑞幸咖啡都是同学们常去的地方。
    今天的行程约5公里，步行耗时约1小时，非常充实的一天！

    校园附近的设施很齐全，有超市、药店、洗衣店，生活非常便利。
    乘坐地铁昌平线可以从市区直达沙河站，出站后步行约15分钟即可到达校区。
    明天计划去中央财经大学沙河校区逛逛，听说那边的食堂也很不错。
    """

    print("=" * 60)
    print("  哈夫曼无损压缩测试")
    print("=" * 60)

    print(f"\n原始文本 ({len(diary)} 个字符):")
    print(diary[:200] + "...")

    # 编码
    compressed, orig_size, comp_size = huffman_encode(diary)

    print(f"\n压缩结果:")
    print(f"  原始 UTF-8 字节数: {orig_size}")
    print(f"  压缩后字节数:      {comp_size}")
    print(f"  压缩率:            {comp_size / orig_size:.2%}")
    print(f"  节省空间:          {(1 - comp_size / orig_size) * 100:.1f}%")

    # 解码验证
    decoded = huffman_decode(compressed)

    print(f"\n解码验证:")
    print(f"  解码文本长度: {len(decoded)} 字符")
    print(f"  与原文本完全一致: {decoded == diary}")

    if decoded != diary:
        for i, (a, b) in enumerate(zip(diary, decoded)):
            if a != b:
                print(f"  首次差异位置 {i}: '{a}' vs '{b}'")
                break

    # 追加测试：重复文本（哈夫曼对重复模式压缩效果更好）
    print(f"\n{'=' * 60}")
    print(f"  追加测试：重复文本压缩效果")
    print(f"{'=' * 60}")
    repeated = "北京邮电大学沙河校区欢迎你！" * 200
    comp2, orig2, comp2_size = huffman_encode(repeated)
    decoded2 = huffman_decode(comp2)
    print(f"  原始 UTF-8 字节数: {orig2}")
    print(f"  压缩后字节数:      {comp2_size}")
    print(f"  压缩率:            {comp2_size / orig2:.2%}")
    print(f"  节省空间:          {(1 - comp2_size / orig2) * 100:.1f}%")
    print(f"  解压验证:          {decoded2 == repeated}")
