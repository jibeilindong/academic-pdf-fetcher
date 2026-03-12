---
name: academic-pdf-fetcher
description: 学术论文智能搜索与下载 - 支持自然语言查询、多来源检索、智能去重、多来源下载 PDF
homepage: https://github.com/openclaw/skills
metadata:
  openclaw:
    emoji: 📄
---

# Academic PDF Fetcher 📄

学术论文智能搜索与下载工具 - 整合检索与下载，一站式服务

## 触发条件

**必须使用此技能的场景**：
- 用户说"下载论文"、"找篇论文"、"论文下载"
- 用户说"搜一下xxx的论文"、"帮我下这篇论文"
- 用户说"search for papers"、"download paper"
- 用户说自然语言如"XXX在XXX发的所有论文"
- 用户说"批量下载论文"

---

## 智能识别

| 输入类型 | 识别规则 | 示例 |
|:---|:---|:---|
| DOI | 以 10. 开头 | `10.3389/fmicb.2022.936726` |
| PMID | 纯数字(5-10位) | `38053584` |
| 作者 | 英文名格式优先 | `Sun HL`, `Xu Jian`, `Chen R` |
| 单位 | 机构名称 | `{单位名}` |
| 自然语言 | 句子/问题 | "{作者} 在 {单位} 发的论文" |

### ⚠️ 重要提示

**中文名检索说明**：
- PubMed 中的作者名是英文名，不是中文名
- 建议使用英文名检索以获得更精确结果
- 例如：`孙绘梨` → `Sun HL` 或 `Sun Huili`
| 文件 | DOI/PMID列表 | `dois.txt` |

---

## Phase 1: 智能查询解析

### 自然语言解析

当用户输入自然语言时，自动解析为结构化查询：

```
输入: "{作者} 在 {单位} 发的论文"
     ↓
解析结果:
{
    "author": "{作者名}",
    "affiliation": "{单位名}"
}
```

### 检索词动态生成

根据解析结果动态生成多组检索词：

```python
# 输入: author="徐健", affiliation="青岛能源所"
# 输出:
queries = [
    "Xu Jian[Author]",
    "Xu J[Author]",
    "Xu Jian[Author] AND QIBEBT",
    "徐健",
    ...
]
```

### 单位名称变体

| 输入单位 | 变体 |
|:---|:---|
| 青岛能源所 | QIBEBT, Qingdao Institute, CAS |
| 中科院 | Chinese Academy of Sciences, CAS |
| 清华大学 | Tsinghua University, THU |
| 北京大学 | Peking University, PKU |

---

## Phase 2: 多来源检索

### 检索来源

| 数据源 | 覆盖范围 | 优先级 |
|:---|:---|:---:|
| **PubMed** | 生物医学论文 | 1 |
| **Semantic Scholar** | AI学术搜索 | 2 |
| **OpenAlex** | 2亿+论文 | 3 |

---

## Phase 3: 结果合并与去重

- 基于 DOI 精确去重
- 排序：相关性 > 时间

---

## Phase 4: PDF 下载

### 下载优先级

| 优先级 | 来源 | 说明 |
|:---:|:---|:---|
| 1 | PMC | 免费，优先 |
| 2 | 出版社 OA | Nature, BMC, Frontiers 等 |
| 3 | SciHub | 多域名尝试 |
| 4 | OpenAlex | 免费OA |
| 5 | Semantic Scholar | API下载 |
| 6 | LibGen | 备用 |

### PDF 验证（必须！）

1. 验证 Magic Number (`%PDF`)
2. 验证文件大小 > 5KB

---

## 使用示例

### 示例1：自然语言检索
```
输入: "徐健 在 青岛能源所 发的论文"
→ 自然语言解析 → 多来源检索 → 返回论文列表 → 用户选择 → 下载
```

### 示例2：DOI直接下载
```
输入: "10.3389/fmicb.2022.936726"
→ DOI识别 → 直接下载 PDF
```

### 示例3：批量下载
```
输入: "批量下载这些论文
10.1038/s41467-023-36964-5
10.1186/s40168-026-02339-3"
→ 批量下载 → 进度条显示 → 输出报告
```

### 示例4：文件输入
```
输入: "下载这个文件里的论文"
→ 读取文件中的DOI列表 → 逐一下载
```

---

## 输出示例

### 论文列表
```
找到 18 篇论文：

[1] Reconstruction of coral holobionts...
    DOI: 10.1186/s40168-026-02338-4
    期刊: Microbiome (2026)

[2] RamEx: an R package...
    DOI: 10.1186/s40168-026-02339-3
    期刊: Microbiome (2026)
...
```

### 下载报告
```
========================================
文献下载报告
========================================
总数量: 10
成功: 7 | 失败: 3
总耗时: 2分30秒

[✅] 10.1186/s40168-026-02339-3
    来源: 出版社OA
    文件: ~/downloads/xxx.pdf

[❌] 10.1016/j.biortech.2025.133803
    原因: 所有来源均失败
========================================
```

---

## 参数说明

| 参数 | 类型 | 默认 | 说明 |
|:---|:---|:---:|:---|
| author | str | - | 作者名 |
| affiliation | str | "" | 单位名称 |
| max_results | int | 20 | 返回论文数量 |
| input_file | str | - | DOI列表文件 |

---

## 📁 PDF 文件命名规范

下载的 PDF 文件按以下格式自动命名：

```
{期刊缩写}_{年份}_{关键词}.pdf
```

### 示例

| DOI | 文件名 |
|:---|:---|
| 10.1186/s40168-026-02338-4 | `Microbiome_2026_reconstruction-coral.pdf` |
| 10.1038/s41467-025-63929-7 | `NatCommun_2025_AI-powered-digital.pdf` |
| 10.1038/s43705-022-00188-3 | `ISMECommun_2022_single-cell-Raman.pdf` |

### 期刊缩写映射

| 期刊 | 缩写 |
|:---|:---|
| Microbiome | Microbiome |
| Nature Communications | NatCommun |
| ISME Communications | ISMECommun |
| Frontiers in Microbiology | FrontMicrobiol |
| ACS Synthetic Biology | ACSSynBio |
| Lab Chip | LabChip |
| mSystems | mSystems |
| ... | ... |

---

## 工具依赖

```python
requests
beautifulsoup4
tqdm
aiohttp
```

---

## 错误处理

| 错误 | 处理方式 |
|:---|:---|
| 搜索无结果 | 扩大搜索词，尝试变体 |
| 单来源失败 | 切换其他来源 |
| PDF 下载失败 | 尝试下一个来源 |
| 网络超时 | 重试1次 |

---

## ⚠️ 重要提醒

1. **必须动态生成检索词**: 根据输入的作者名和单位生成多种变体
2. **必须多来源检索**: 并行多个数据源
3. **必须结果去重**: 基于 DOI 精确去重
4. **必须验证PDF**: 下载后验证 Magic Number
