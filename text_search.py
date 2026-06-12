#!/usr/bin/env python3
"""
text_search.py
纯手写全文检索引擎。
- 倒排索引（手写哈希表）
- BM25 排序算法
- 中文 n-gram 分词（不依赖 jieba）
- 零第三方库依赖
"""


# ==================== 中文分词 ====================

def chinese_tokenize(text):
    """
    简单中文分词：
    - 连续中文字符按 2-gram 切分（bigram）
    - 英文/数字按空格和标点切分为单词
    - 停用词过滤
    """
    stopwords = {
        "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
        "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
        "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那", "被",
        "从", "中", "年", "月", "日", "时", "分", "与", "对", "及", "等",
        "可以", "以", "为", "来", "但", "个", "而", "所", "之", "其", "把",
        "让", "向", "又", "或", "地", "得", "能", "如", "这个", "那个",
        "什么", "怎么", "那么", "这么", "比较", "虽然", "因为", "所以",
        "而且", "但是", "如果", "虽然", "已经", "还是", "只是", "不过",
    }

    tokens = []
    # 分离中文和非中文部分
    current_cn = []
    current_en = []

    for ch in text:
        if '一' <= ch <= '鿿':
            # 中文字符
            if current_en:
                word = "".join(current_en).lower()
                if word not in stopwords and len(word) > 0:
                    tokens.append(word)
                current_en = []
            current_cn.append(ch)
        else:
            # 非中文字符
            if current_cn:
                # 对中文部分做 bigram
                cn_str = "".join(current_cn)
                for i in range(len(cn_str) - 1):
                    bigram = cn_str[i:i + 2]
                    if bigram not in stopwords:
                        tokens.append(bigram)
                # 也加入单字（用于短词匹配）
                if len(cn_str) == 1:
                    tokens.append(cn_str)
                current_cn = []
            if ch.isalnum():
                current_en.append(ch)
            else:
                if current_en:
                    word = "".join(current_en).lower()
                    if word not in stopwords and len(word) > 0:
                        tokens.append(word)
                    current_en = []

    # 处理末尾
    if current_cn:
        cn_str = "".join(current_cn)
        for i in range(len(cn_str) - 1):
            bigram = cn_str[i:i + 2]
            if bigram not in stopwords:
                tokens.append(bigram)
        if len(cn_str) == 1:
            tokens.append(cn_str)
    if current_en:
        word = "".join(current_en).lower()
        if word not in stopwords and len(word) > 0:
            tokens.append(word)

    return tokens


# ==================== 倒排索引 ====================

class InvertedIndex:
    """
    手写倒排索引。
    结构: {token: [(doc_id, term_freq), ...]}
    """

    def __init__(self):
        self.index = {}          # token -> [(doc_id, tf), ...]
        self.doc_lengths = {}    # doc_id -> 文档长度（token 数）
        self.doc_count = 0
        self.avg_doc_length = 0.0
        self.total_length = 0

    def add_document(self, doc_id, tokens):
        """添加一个文档到索引"""
        self.doc_count += 1
        doc_len = len(tokens)
        self.doc_lengths[doc_id] = doc_len
        self.total_length += doc_len

        # 统计词频
        tf_map = {}
        for t in tokens:
            tf_map[t] = tf_map.get(t, 0) + 1

        for token, tf in tf_map.items():
            if token not in self.index:
                self.index[token] = []
            self.index[token].append((doc_id, tf))

    def finalize(self):
        """构建完成后计算平均文档长度"""
        if self.doc_count > 0:
            self.avg_doc_length = self.total_length / self.doc_count

    def get_postings(self, token):
        """获取 token 的倒排列表: [(doc_id, tf), ...]"""
        return self.index.get(token, [])

    def get_doc_freq(self, token):
        """获取 token 出现在多少个文档中"""
        return len(self.index.get(token, []))


# ==================== BM25 算法 ====================

class BM25:
    """
    Okapi BM25 全文检索算法。
    纯手写实现，零依赖。

    BM25 公式:
    score(D, Q) = Σ IDF(qi) * (tf(qi,D) * (k1 + 1)) / (tf(qi,D) + k1 * (1 - b + b * |D| / avgdl))
    IDF(qi) = log((N - n(qi) + 0.5) / (n(qi) + 0.5) + 1)
    """

    def __init__(self, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.index = InvertedIndex()

    def build_index(self, documents):
        """
        从文档列表构建索引。
        documents: [(doc_id, text), ...]
        """
        for doc_id, text in documents:
            tokens = chinese_tokenize(text)
            self.index.add_document(doc_id, tokens)
        self.index.finalize()

    def _idf(self, doc_freq):
        """计算 IDF 值"""
        n = self.index.doc_count
        df = doc_freq
        # 标准 BM25 IDF 公式，加 1 防止负值
        import math
        return math.log((n - df + 0.5) / (df + 0.5) + 1.0)

    def search(self, query, top_k=20):
        """
        搜索查询，返回 BM25 得分最高的 top_k 个文档。
        返回: [(doc_id, score), ...] 按得分降序
        """
        query_tokens = chinese_tokenize(query)
        if not query_tokens:
            return []

        # 计算每个文档的 BM25 得分
        scores = {}  # doc_id -> score

        for token in query_tokens:
            postings = self.index.get_postings(token)
            if not postings:
                continue

            df = len(postings)
            idf = self._idf(df)

            for doc_id, tf in postings:
                doc_len = self.index.doc_lengths.get(doc_id, 0)
                avg_dl = self.index.avg_doc_length

                # BM25 TF 公式
                numerator = tf * (self.k1 + 1)
                denominator = tf + self.k1 * (1 - self.b + self.b * doc_len / max(avg_dl, 1))
                score = idf * numerator / denominator

                scores[doc_id] = scores.get(doc_id, 0.0) + score

        # 手写排序（选择排序降序，取 top_k）
        items = list(scores.items())
        n = len(items)
        for i in range(min(top_k, n)):
            max_idx = i
            for j in range(i + 1, n):
                if items[j][1] > items[max_idx][1]:
                    max_idx = j
            if max_idx != i:
                items[i], items[max_idx] = items[max_idx], items[i]

        return items[:top_k]


# ==================== 便捷函数 ====================

def build_search_engine(documents):
    """
    构建全文检索引擎。
    documents: [(doc_id, text), ...]
    返回: BM25 实例
    """
    engine = BM25()
    engine.build_index(documents)
    return engine


def search_documents(engine, query, top_k=20):
    """
    在引擎中搜索。
    返回: [(doc_id, score), ...]
    """
    return engine.search(query, top_k)


# ==================== 测试入口 ====================

if __name__ == "__main__":
    import sys
    import io
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    print("=" * 60)
    print("  BM25 全文检索引擎测试")
    print("=" * 60)

    # 测试文档
    docs = [
        (1, "今天来到了北京邮电大学沙河校区参观。校园环境优美，建筑风格现代简约。"),
        (2, "中央财经大学沙河校区的图书馆很有名，很多同学在那里学习。"),
        (3, "北航沙河校区的食堂很好吃，推荐麻辣香锅和红烧肉。"),
        (4, "沙河大学城的美食很多，煎饼果子、烤冷面、手抓饼应有尽有。"),
        (5, "周末骑自行车环游沙河大学城，经过了北邮、北航、中财等大学。"),
        (6, "北邮沙河校区的秋天最美，银杏叶变黄，整个校园金灿灿的。"),
        (7, "今天在图书馆看了一天书，晚上去了咖啡馆喝咖啡。"),
        (8, "沙河校区附近的超市和药店都很近，生活非常便利。"),
        (9, "北航的体育馆设施很齐全，有游泳池和健身房。"),
        (10, "从市区乘坐地铁昌平线可以直达沙河站，交通还算方便。"),
    ]

    engine = build_search_engine(docs)

    queries = ["沙河校区", "食堂美食", "图书馆", "北邮", "秋天银杏", "交通地铁"]

    for q in queries:
        results = search_documents(engine, q, top_k=5)
        print(f"\n查询: '{q}'")
        for doc_id, score in results:
            text = docs[doc_id - 1][1][:60]
            print(f"  [{doc_id}] score={score:.4f} | {text}...")

    print(f"\n索引统计:")
    print(f"  文档数: {engine.index.doc_count}")
    print(f"  平均文档长度: {engine.index.avg_doc_length:.1f} tokens")
    print(f"  词项数: {len(engine.index.index)}")
