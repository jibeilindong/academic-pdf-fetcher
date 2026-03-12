#!/usr/bin/env python3
"""
智能文献检索模块 - 通用版 v2.0
支持：精确PubMed查询 + 单位检索 + 作者过滤
修复：命令行参数解析、中文名映射、Google学术补充
"""

import re
import sys
import json
import argparse
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import urllib.parse
import time

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# 中文名 → 英文名 映射（常见姓氏）
CHINESE_NAME_MAP = {
    "孙绘梨": ["Sun HL", "Huili Sun", "Sun Huili"],
    "徐健": ["Xu J", "Jian Xu", "Xu Jian"],
    "张珊珊": ["Zhang S", "Shanshan Zhang", "Zhang Shanshan"],
    "吕雪峰": ["Lu XF", "Xuefeng Lu", "Lu Xuefeng"],
    "栾国栋": ["Luan G", "Guodong Luan", "Luan Guodong"],
}


@dataclass
class Paper:
    title: str
    doi: str
    pmid: str = ""
    authors: str = ""
    journal: str = ""
    year: int = 0
    source: str = ""


def get_english_names(chinese_name: str) -> List[str]:
    """中文名转换为英文名变体"""
    if chinese_name in CHINESE_NAME_MAP:
        return CHINESE_NAME_MAP[chinese_name]
    
    # 尝试自动转换
    # 假设格式：姓 名 → Sun HL
    if len(chinese_name) >= 2:
        surname = chinese_name[0]
        given_name = chinese_name[1:]
        
        # 常见姓的拼音映射
        surname_map = {
            "孙": "Sun", "徐": "Xu", "张": "Zhang", "李": "Li", "王": "Wang",
            "刘": "Liu", "陈": "Chen", "杨": "Yang", "赵": "Zhao", "黄": "Huang",
            "周": "Zhou", "吴": "Wu", "朱": "Zhu", "马": "Ma", "胡": "Hu",
            "郭": "Guo", "何": "He", "林": "Lin", "高": "Gao", "罗": "Luo",
            "郑": "Zheng", "谢": "Xie", "宋": "Song", "唐": "Tang", "曹": "Cao",
            "邓": "Deng", "彭": "Peng", "曾": "Zeng", "肖": "Xiao", "田": "Tian",
            "董": "Dong", "袁": "Yuan", "潘": "Pan", "于": "Yu", "蒋": "Jiang",
            "杜": "Du", "叶": "Ye", "程": "Cheng", "魏": "Wei", "吕": "Lu",
        }
        
        if surname in surname_map:
            english_surname = surname_map[surname]
            # 名字首字母
            initials = " ".join([n[0].upper() for n in given_name if n])
            return [
                f"{english_surname} {initials}",
                f"{english_surname} {given_name}",
                f"{given_name} {english_surname}",
            ]
    
    return [chinese_name]


def get_affiliation_variants(affiliation: str) -> List[str]:
    """获取单位名称变体"""
    affiliation_map = {
        "青岛能源所": ["QIBEBT", "Qingdao Institute of Bioenergy and Bioprocess Technology", 
                     "Qingdao Institute of Biophysics", "Chinese Academy of Sciences"],
        "青能所": ["QIBEBT", "Qingdao Institute of Bioenergy and Bioprocess Technology"],
        "中科院": ["Chinese Academy of Sciences", "CAS"],
        "中科院青能所": ["QIBEBT", "Qingdao Institute of Bioenergy and Bioprocess Technology", "CAS"],
        "清华大学": ["Tsinghua University", "THU"],
        "北京大学": ["Peking University", "PKU"],
    }
    
    variants = [affiliation]
    for known, vs in affiliation_map.items():
        if known in affiliation:
            variants.extend(vs)
    
    return list(dict.fromkeys(variants))[:5]


def search_pubmed(query: str, max_results: int = 20) -> List[str]:
    """搜索 PubMed 获取 PMID 列表"""
    try:
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={urllib.parse.quote(query)}&retmax={max_results}&sort=date"
        resp = requests.get(url, headers=HEADERS, timeout=30)
        
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, 'xml')
            ids = soup.find_all('Id')
            return [id_elem.get_text() for id_elem in ids]
    except Exception as e:
        print(f"  PubMed 查询错误: {e}")
    return []


def get_paper_details(pmid: str) -> Optional[Paper]:
    """获取论文详情"""
    try:
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id={pmid}&retmode=json"
        resp = requests.get(url, headers=HEADERS, timeout=30)
        
        if resp.status_code == 200:
            data = resp.json()
            result = data.get('result', {})
            if pmid in result:
                info = result[pmid]
                
                # DOI
                doi = ""
                articleids = info.get('articleids', [])
                for item in articleids:
                    if isinstance(item, dict) and item.get('idtype') == 'doi':
                        doi = item.get('value', '')
                        break
                
                # 作者
                authors_list = []
                authors_data = info.get('authors', [])
                if isinstance(authors_data, list):
                    for auth in authors_data[:20]:
                        if isinstance(auth, dict):
                            authors_list.append(auth.get('name', ''))
                
                return Paper(
                    title=info.get('title', ''),
                    doi=doi,
                    pmid=pmid,
                    authors=', '.join(authors_list),
                    journal=info.get('source', ''),
                    year=int(info.get('pubdate', '0')[:4]) if info.get('pubdate') else 0,
                    source='PubMed'
                )
    except Exception:
        pass
    return None


def search_google_scholar(author: str, affiliation: str, max_results: int = 10) -> List[Paper]:
    """通过 Google 学术搜索获取论文（备选方案）"""
    results = []
    
    # 构建查询
    query_parts = [author]
    if affiliation:
        aff_variants = get_affiliation_variants(affiliation)
        query_parts.append(aff_variants[0])
    
    query = " ".join(query_parts)
    encoded_query = urllib.parse.quote(query)
    
    # Google 学术 URL（需要手动访问，无法直接API）
    # 这里返回空列表，由主搜索流程处理
    return results


def search_by_author_affiliation(author: str = "", affiliation: str = "", max_results: int = 20) -> List[Paper]:
    """
    精确检索：支持多种查询组合 v2.0
    
    Args:
        author: 作者名（支持中文名或英文名）
        affiliation: 单位名称
        max_results: 最大结果数
    
    Returns:
        论文列表
    """
    results = []
    seen_dois = set()
    
    # 检查是否是中文名
    is_chinese = bool(re.search(r'[\u4e00-\u9fff]', author))
    
    # 获取所有要搜索的名称
    search_names = []
    if is_chinese:
        search_names = get_english_names(author)
        search_names.append(author)  # 也搜索中文名
    else:
        search_names = [author]
    
    # 单位变体
    affiliation_variants = get_affiliation_variants(affiliation) if affiliation else []
    
    # 构建查询组合
    queries = []
    
    # 组合1：名称 + 单位
    for name in search_names[:3]:
        if affiliation:
            for aff in affiliation_variants[:2]:
                queries.append(f'{name}[Author] AND ({aff})')
        else:
            queries.append(f'{name}[Author]')
    
    # 组合2：仅名称
    for name in search_names[:3]:
        if not affiliation:
            queries.append(f'{name}[Author]')
    
    # 去重
    queries = list(dict.fromkeys(queries))
    
    print(f"  生成查询: {queries[:3]}...")
    
    # 执行查询
    for query in queries:
        if len(results) >= max_results:
            break
            
        pmids = search_pubmed(query, max_results)
        
        for pmid in pmids:
            if len(results) >= max_results:
                break
            
            paper = get_paper_details(pmid)
            if paper and paper.doi and paper.doi not in seen_dois:
                # 验证作者匹配
                if is_chinese:
                    # 检查英文名是否在作者列表中
                    match = False
                    for name in search_names:
                        if name.lower() in paper.authors.lower():
                            match = True
                            break
                    if not match:
                        continue
                
                seen_dois.add(paper.doi)
                results.append(paper)
                print(f"    -> {paper.title[:50]}... [{paper.year}]")
            
            time.sleep(0.1)  # 避免请求过快
    
    # 去重并排序
    results = deduplicate_papers(results)
    results.sort(key=lambda x: x.year, reverse=True)
    
    return results[:max_results]


def deduplicate_papers(papers: List[Paper]) -> List[Paper]:
    """去重"""
    seen = set()
    unique = []
    for p in papers:
        if p.doi and p.doi not in seen:
            seen.add(p.doi)
            unique.append(p)
    return unique


def main():
    """测试入口 - 支持 argparse"""
    parser = argparse.ArgumentParser(description='智能文献检索')
    parser.add_argument('--author', '-a', type=str, help='作者名（支持中文或英文）')
    parser.add_argument('--affiliation', type=str, default='', help='单位名称')
    parser.add_argument('--max_results', '-n', type=int, default=20, help='最大结果数')
    
    args = parser.parse_args()
    
    if not args.author:
        # 兼容旧格式
        if len(sys.argv) > 1:
            args.author = sys.argv[1]
        if len(sys.argv) > 2:
            args.affiliation = sys.argv[2]
        if len(sys.argv) > 3:
            args.max_results = int(sys.argv[3])
    
    if not args.author:
        print("用法: python searcher.py --author <作者名> [--affiliation <单位>] [--max_results <数量>]")
        print("示例: python searcher.py -a 孙绘梨 --affiliation 青岛能源所 -n 20")
        print("      python searcher.py -a 'Sun HL' -n 10")
        sys.exit(1)
    
    print(f"检索: {args.author} {args.affiliation}")
    print("="*60)
    
    results = search_by_author_affiliation(args.author, args.affiliation, args.max_results)
    
    print(f"\n找到 {len(results)} 篇论文\n")
    
    for i, paper in enumerate(results, 1):
        print(f"[{i}] {paper.title[:70]}...")
        print(f"    DOI: {paper.doi}")
        print(f"    作者: {paper.authors[:60]}..." if len(paper.authors) > 60 else f"    作者: {paper.authors}")
        print(f"    期刊: {paper.journal} ({paper.year})")
        print()


if __name__ == "__main__":
    main()
