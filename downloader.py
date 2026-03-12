#!/usr/bin/env python3
"""
文献多线程高速下载器 v3.3
- 使用 ThreadPoolExecutor 并行下载
- 保留原版下载器的成功率
- 速度比串行提升 10-20 倍
"""

import os
import re
import time
import argparse
import requests
from pathlib import Path
from typing import Optional, List, Tuple
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

# 下载目录
DOWNLOAD_DIR = Path.home() / ".openclaw" / "workspace" / "downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

SCIHUB_DOMAINS = ["sci-hub.se", "sci-hub.st", "sci-hub.wf", "sci-hub.shop"]


def is_valid_pdf(filepath: Path) -> bool:
    try:
        if not filepath.exists() or filepath.stat().st_size < 5000:
            return False
        with open(filepath, 'rb') as f:
            return f.read(4) == b'%PDF'
    except:
        return False


def normalize_doi(doi: str) -> str:
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi.strip())
    return re.sub(r'["\'\s]', '', doi)


# 期刊缩写映射
JOURNAL_ABBR = {
    'microbiome': 'Microbiome',
    'nat commun': 'NatCommun',
    'nature communications': 'NatCommun',
    'isme commun': 'ISMECommun',
    'front bioeng biotech': 'FrontBioeng',
    'front microbiol': 'FrontMicrobiol',
    'acs synth biol': 'ACSSynBio',
    'lab chip': 'LabChip',
    'biosens bioelectron': 'BiosensBioelectron',
    'bioresour technol': 'BioresourTechnol',
    'water res': 'WaterRes',
    'metab eng': 'MetabEng',
    'm systems': 'mSystems',
    'm bio': 'mBio',
    'bioinformatics': 'Bioinformatics',
    'genome biol': 'GenomeBiol',
    'plant cell': 'PlantCell',
    'plant physiol': 'PlantPhysiol',
    'plant j': 'PlantJ',
    'biotechnol biofuels': 'BiotechnolBiofuels',
    'cell host microbe': 'CellHostMicrobe',
    'mol plant': 'MolPlant',
    'trends plant sci': 'TrendsPlantSci',
    'sci total environ': 'SciTotalEnviron',
}


def get_journal_abbr(title: str, doi: str = '') -> str:
    """从标题或DOI提取期刊缩写"""
    # 先尝试从DOI页面获取
    try:
        resp = requests.get(f"https://doi.org/{doi}", headers=HEADERS, timeout=8, allow_redirects=True)
        if resp.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, 'lxml')
            meta_journal = soup.find('meta', attrs={'name': 'citation_journal_title'})
            if meta_journal:
                journal = meta_journal.get('content', '').lower()
                if journal in JOURNAL_ABBR:
                    return JOURNAL_ABBR[journal]
                return journal.title()[:20]
    except:
        pass
    
    # 从DOI/标题文本匹配
    text = (title + ' ' + doi).lower()
    for key, abbr in JOURNAL_ABBR.items():
        if key in text:
            return abbr
    return 'Journal'


def extract_first_author_from_title(title: str) -> str:
    """尝试从标题提取第一作者（通常在标题后）"""
    # 一般标题格式: "Author1, Author2. Title"
    # 返回第一个逗号前的作者姓氏
    return 'Paper'


def make_filename(doi: str, title: str = '', year: str = '', author: str = '') -> str:
    """生成规范化的文件名 {作者}_{年份}_{期刊}_{关键词}.pdf"""
    # 提取期刊
    journal = get_journal_abbr(title, doi)
    
    # 提取年份：从DOI提取
    if not year:
        match = re.search(r'[a-z]+\d*\.?\d*-(\d{2,3})-', doi)
        if match:
            yy = match.group(1)
            if len(yy) == 3:
                yy = yy[1:]
            year = f"20{yy}" if int(yy) <= 50 else f"19{yy}"
        else:
            year = 'Unknown'
    
    # 提取第一作者姓氏
    if not author:
        author = extract_first_author_from_title(title)
    
    # 提取关键词
    if title:
        stopwords = {'a', 'an', 'the', 'of', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'by', 'with', 'from', 'through', 'single', 'cell', 'based', 'using', 'analysis', 'study', 'effects', 'role'}
        words = re.findall(r'[a-zA-Z]{4,}', title.lower())
        keywords = [w for w in words if w not in stopwords][:2]
        keyword = '-'.join(keywords) if keywords else 'paper'
    else:
        keyword = 'paper'
    
    # 生成文件名: {作者}_{年份}_{期刊}_{关键词}.pdf
    filename = f"{author}_{year}_{journal}_{keyword}.pdf"
    return filename


def get_final_url(doi: str) -> Optional[str]:
    """获取 DOI 重定向后的 URL"""
    try:
        resp = requests.get(f"https://doi.org/{doi}", headers=HEADERS, timeout=15, allow_redirects=True)
        return resp.url if resp.status_code == 200 else None
    except:
        return None


def find_pdf_on_page(url: str) -> Optional[str]:
    """从 HTML 页面找 PDF 链接"""
    try:
        from bs4 import BeautifulSoup
        resp = requests.get(url, headers=HEADERS, timeout=15)
        soup = BeautifulSoup(resp.text, 'lxml')
        for a in soup.find_all('a', href=True):
            href = a['href']
            if '.pdf' in href.lower():
                if not href.startswith('http'):
                    from urllib.parse import urljoin
                    return urljoin(url, href)
                return href
    except:
        pass
    return None


def get_publisher_urls(doi: str) -> List[Tuple[str, str]]:
    urls = []
    aid = doi.split('/')[-1]
    final_url = get_final_url(doi)
    
    if final_url:
        # 先尝试页面上的 PDF 链接
        pdf_link = find_pdf_on_page(final_url)
        if pdf_link:
            urls.append((pdf_link, "页面PDF"))
        
        # BMC Microbiome
        if 's40168' in doi:
            urls.append((f"https://bmcmicrobiol.biomedcentral.com/articles/10.1186/{aid}.pdf", "BMC"))
            urls.append((f"https://microbiomejournal.biomedcentral.com/articles/10.1186/{aid}.pdf", "BMC2"))
        
        # ISME Commun
        if 's43705' in doi:
            urls.append((f"https://www.nature.com/articles/{aid}.pdf", "Nature"))
        
        # Nature Comm
        if 's41467' in doi:
            urls.append((f"https://www.nature.com/articles/{aid}.pdf", "Nature"))
            urls.append((f"https://media.nature.com/original/nature-pdf/{aid}.pdf", "Nature2"))
        
        # Frontiers
        if 'frontiers' in doi:
            did = doi.replace('/', '%2F')
            urls.append((f"https://www.frontiersin.org/articles/{did}/pdf", "Frontiers"))
        
        # ACS
        if 'acssynbio' in doi:
            urls.append((f"https://pubs.acs.org/doi/pdf/10.1021/{aid}", "ACS"))
        
        # RSC
        if any(x in doi for x in ['d2lc', 'd0lc', 'd0an', 'd4an']):
            urls.append((f"https://pubs.rsc.org/en/content/articlepdf/{aid}.pdf", "RSC"))
        
        # ASM
        if '10.1128' in doi:
            urls.append((f"https://journals.asm.org/doi/pdf/10.1128/{aid}", "ASM"))
        
        # Elsevier
        if '10.1016' in doi:
            urls.append((f"https://www.sciencedirect.com/science/article/pii/{aid}/pdf", "Elsevier"))
    
    # SciHub 备用
    for domain in SCIHUB_DOMAINS:
        urls.append((f"https://{domain}/{doi}", f"SciHub({domain})"))
    
    return urls


def try_download(doi: str) -> Tuple[str, bool, str]:
    """尝试下载单个 DOI"""
    doi = normalize_doi(doi)
    
    # 先获取标题信息
    title = ""
    year = ""
    author = ""
    try:
        resp = requests.get(f"https://doi.org/{doi}", headers=HEADERS, timeout=15, allow_redirects=True)
        if resp.status_code == 200:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, 'lxml')
            # 尝试获取标题
            meta = soup.find('meta', attrs={'name': 'citation_title'})
            if meta:
                title = meta.get('content', '')[:100]
            # 尝试获取年份
            meta_year = soup.find('meta', attrs={'name': 'citation_publication_date'})
            if meta_year:
                year = meta_year.get('content', '')[:4]
            if not year:
                year_match = re.search(r'/(\d{4})/', resp.url)
                if year_match:
                    year = year_match.group(1)
            # 尝试获取第一作者
            meta_author = soup.find('meta', attrs={'name': 'citation_author'})
            if meta_author:
                author_text = meta_author.get('content', '')
                # 取第一个作者的姓氏
                author_match = re.search(r'([^,\s]+)', author_text)
                if author_match:
                    author = author_match.group(1).title()
    except:
        pass
    
    # 生成规范化文件名
    filename = make_filename(doi, title, year, author)
    filepath = DOWNLOAD_DIR / filename
    
    for url, source in get_publisher_urls(doi):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20, stream=True)
            if resp.status_code == 200:
                content = resp.content
                if len(content) > 5000 and content[:4] == b'%PDF':
                    with open(filepath, 'wb') as f:
                        f.write(content)
                    return doi, True, source
        except:
            continue
    
    return doi, False, "失败"


def download_batch(dois: List[str], max_workers: int = 15):
    """多线程批量下载"""
    print(f"\n🚀 高速下载 {len(dois)} 篇论文 (线程数: {max_workers})")
    print("=" * 60)
    
    start = datetime.now()
    results = []
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(try_download, doi): doi for doi in dois}
        
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            status = "✅" if result[1] else "❌"
            print(f"[{status}] {result[0]:<38} | {result[2]}")
    
    elapsed = (datetime.now() - start).total_seconds()
    success = sum(1 for r in results if r[1])
    
    print("=" * 60)
    print(f"完成: ✅ {success}/{len(dois)} | 耗时: {elapsed:.1f}秒 | 速度: {len(dois)/elapsed:.1f} 篇/秒")
    
    return results


def main():
    parser = argparse.ArgumentParser(description="多线程高速文献下载器 v3.3")
    parser.add_argument("-d", "--doi_list", help="DOI列表(逗号分隔)")
    parser.add_argument("-f", "--input_file", help="DOI文件")
    parser.add_argument("-w", "--workers", type=int, default=15, help="并发线程数")
    args = parser.parse_args()
    
    dois = []
    if args.doi_list:
        dois = [d.strip() for d in args.doi_list.split(",") if d.strip()]
    elif args.input_file:
        with open(args.input_file) as f:
            dois = [line.strip() for line in f if line.strip()]
    
    if not dois:
        print("用法: python downloader_fast.py -d \"DOI1,DOI2\"")
        return
    
    download_batch(dois, max_workers=args.workers)


if __name__ == "__main__":
    main()
