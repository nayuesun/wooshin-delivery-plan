"""Validate copied ERP grid text and render the public page without Excel."""
import argparse
import csv
import html
import json
import math
import os
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))


def plan_dates(base, headers):
    dates = [base + timedelta(days=i) for i in range(len(headers))]
    if not dates or any(str(h).strip().zfill(2) != d.strftime('%d') for h, d in zip(headers, dates)):
        raise ValueError('화면 날짜 열과 처리일이 일치하지 않습니다.')
    return [d.isoformat() for d in dates]


def quantity(value, blank_zero=False, nonnegative=False):
    if value is None or str(value).strip() == '':
        if blank_zero:
            return 0
        raise ValueError('필수 재고 값이 없습니다.')
    text = str(value).strip()
    if not re.fullmatch(r'-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.0+)?', text):
        raise ValueError('잘못된 수량: ' + text[:30])
    number = float(text.replace(',', ''))
    if not math.isfinite(number) or number != int(number) or (nonnegative and number < 0):
        raise ValueError('수량은 유효한 정수여야 합니다.')
    return int(number)


def parse_rows(rows, base):
    expected = ['품목번호', '품목명', '품목분류', '창고명', '구분', '전일재고']
    if len(rows) < 3 or list(rows[1][:6]) != expected or rows[1][-1] != '합계':
        raise ValueError('계획표 열 구조를 확인할 수 없습니다.')
    headers = rows[1]
    dates = plan_dates(base, headers[6:-1])
    groups = OrderedDict()
    for row in rows[2:]:
        if not row or all(v is None or str(v).strip() == '' for v in row):
            continue
        if len(row) != len(headers):
            raise ValueError('열이 누락된 행이 있습니다.')
        code, name, category, warehouse, customer = [str(v or '').strip() for v in row[:5]]
        if category != '2.상품':
            raise ValueError('공개 범위 외 품목분류가 포함되어 있습니다.')
        if not all([code, name, warehouse, customer]):
            raise ValueError('품목 식별 정보가 누락되었습니다.')
        key = (code, warehouse)
        item = groups.setdefault(key, dict(code=code, name=name, category=category, warehouse=warehouse))
        if item['name'] != name:
            raise ValueError('같은 품번의 품목명이 서로 다릅니다.')
        role = 'shipping' if customer == '우신' else 'production'
        if role in item:
            raise ValueError('같은 품목의 구분 행이 중복되었습니다: ' + code)
        values = [quantity(v, blank_zero=True, nonnegative=True) for v in row[6:-1]]
        total = quantity(row[-1], blank_zero=True, nonnegative=True)
        if sum(values) != total:
            raise ValueError('날짜별 수량과 원본 합계가 다릅니다: ' + code)
        item[role] = dict(customer=customer, stock=quantity(row[5]), values=values, total=total)
    if not groups or any('production' not in x or 'shipping' not in x for x in groups.values()):
        raise ValueError('작업계획/출하계획 대응 행이 없습니다.')
    return list(groups.values()), dates


def render_page(template, items, dates, collected_at):
    meta = dict(baseDate=dates[0], dates=dates, collectedAt=collected_at,
                source='K-System 화면 직접 복사', factory='당진공장', category='2.상품')
    safe_json = lambda v: json.dumps(v, ensure_ascii=False).replace('<', '\\u003c')
    out = template.replace('__DATA__', safe_json(items)).replace('__META__', safe_json(meta))
    out = out.replace('__BASE_DISPLAY__', dates[0].replace('-', '. ')+'.')
    out = out.replace('__RANGE_DISPLAY__', dates[0].replace('-', '.')+' — '+dates[-1].replace('-', '.'))
    out = out.replace('__COLLECTED_DISPLAY__', html.escape(collected_at.replace('T', ' ').replace('+09:00', '')))
    if '__DATA__' in out or '__META__' in out:
        raise ValueError('페이지 템플릿 생성 오류')
    return out


def build(tsv, capture, template, output):
    meta = json.loads(capture.read_text(encoding='utf-8'))
    base = date.fromisoformat(meta['baseDate'])
    if meta.get('factory') != '당진공장' or meta.get('category') != '2.상품':
        raise ValueError('수집 범위 확인이 필요합니다.')
    if meta.get('datesVerified') is not True:
        raise ValueError('화면의 날짜 열 확인이 필요합니다.')
    collected = datetime.fromisoformat(meta['collectedAt'])
    if collected.utcoffset() != timedelta(hours=9) or collected.date() != base:
        raise ValueError('처리일과 실제 수집일이 다릅니다.')
    dates = meta['dates']
    if len(dates) != 14 or dates != [(base + timedelta(days=i)).isoformat() for i in range(14)]:
        raise ValueError('14일의 연속된 날짜가 필요합니다.')
    rows = list(csv.reader(tsv.read_text(encoding='utf-8-sig').splitlines(), delimiter='\t'))
    headings = ['품목번호', '품목명', '품목분류', '창고명', '구분', '전일재고']
    headings += [date.fromisoformat(d).strftime('%d') for d in dates] + ['합계']
    items, parsed_dates = parse_rows([['화면 직접 복사'], headings] + rows, base)
    if meta.get('visibleRows') != len(rows) or meta.get('visibleItems') != len(items):
        raise ValueError('수집한 행/품목 수와 화면 확인 수가 다릅니다.')
    page = render_page(template.read_text(encoding='utf-8'), items, parsed_dates, collected.isoformat(timespec='seconds'))
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix('.tmp')
    temporary.write_text(page, encoding='utf-8')
    os.replace(temporary, output)
    return dict(items=len(items), rows=len(rows), dates=dates, collectedAt=meta['collectedAt'],
                productionTotal=sum(p['production']['total'] for p in items),
                shippingTotal=sum(p['shipping']['total'] for p in items),
                yellowCells=sum(n > 0 and p['production']['stock'] < n for p in items for n in p['shipping']['values']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--tsv', required=True, type=Path)
    parser.add_argument('--capture', required=True, type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/index.html')
    args = parser.parse_args()
    result = build(args.tsv, args.capture, ROOT / 'templates/index.html', args.output)
    print(json.dumps(result, ensure_ascii=True))
