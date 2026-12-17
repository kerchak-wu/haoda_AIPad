# -*- coding: utf-8 -*-
"""中文语义判定批量验证 runner（阶段0 验证B）

用法（设备端，联网）：
    python3 语义判定验证.py                       # 跑默认用例集 testcases_task4.json
    python3 语义判定验证.py testcases_task5.json  # 跑指定用例集
    python3 语义判定验证.py --repeat 3            # 全部用例重复跑 3 遍（LLM 非确定性检查）

输出：
    - 控制台逐条结果 + 汇总统计
    - report/验证报告_<时间戳>.json  逐条明细与统计
日志：logs/验证_追加.log

统计口径：
    - 计分用例：expected 非空。命中 expected 记正确。
    - 观察句：expected 为 null，只记录判定结果，不计入准确率。
"""

import os
import sys
import json
import time
import argparse

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from judge_kernel import SemanticJudge

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, 'logs')
REPORT_DIR = os.path.join(BASE_DIR, 'report')


def _log(msg):
    """追加写日志（工程约定：日志一律进 logs/，禁止散落根目录）"""
    try:
        if not os.path.isdir(LOG_DIR):
            os.makedirs(LOG_DIR)
        line = '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg)
        with open(os.path.join(LOG_DIR, '验证_追加.log'), 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass


def load_cases(path):
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['categories'], data['cases']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('casefile', nargs='?',
                        default=os.path.join(BASE_DIR, 'testcases_task4.json'))
    parser.add_argument('--repeat', type=int, default=1,
                        help='全部用例重复运行次数（默认 1）')
    args = parser.parse_args()

    categories, cases = load_cases(args.casefile)
    candidates = {lb: v['desc'] for lb, v in categories.items()}
    placeholder_labels = [lb for lb, v in categories.items() if v.get('placeholder')]

    print('=' * 62)
    print('中文语义判定验证 · 阶段0 验证B')
    print('用例集: %s（%d 类，%d 条用例，重复 %d 遍）' %
          (os.path.basename(args.casefile), len(categories), len(cases), args.repeat))
    if placeholder_labels:
        print('占位组（赛前需用真实话术重跑）: %s' % '、'.join(placeholder_labels))
    print('=' * 62)

    judge = SemanticJudge(default_label=list(candidates.keys())[0])
    if not judge.is_available():
        print('[FATAL] 判定内核不可用：%s' % judge.last_error)
        _log('[FATAL] 内核不可用: %s' % judge.last_error)
        sys.exit(1)
    print('认证成功，开始批量判定\n')

    details = []
    stats = {'total': 0, 'correct': 0, 'scored': 0, 'fallback': 0,
             'latencies': [], 'observation': []}

    for rep in range(1, args.repeat + 1):
        print('---- 第 %d / %d 遍 ----' % (rep, args.repeat))
        for case in cases:
            text = case['text']
            expected = case.get('expected')
            fb_before = judge.fallback_count
            t0 = time.time()
            got = judge.judge_by_meaning(text, candidates)
            latency = time.time() - t0
            is_fallback = judge.fallback_count > fb_before

            if expected is None:
                stats['observation'].append(
                    {'id': case['id'], 'text': text, 'got': got, 'repeat': rep})
                print('[观察] %-14s -> %s' % (case['id'], got))
            else:
                stats['scored'] += 1
                ok = (got == expected)
                if ok:
                    stats['correct'] += 1
                if is_fallback:
                    stats['fallback'] += 1
                stats['latencies'].append(latency)
                mark = 'PASS' if ok else 'FAIL'
                print('[%s] %-14s %-22s -> %-8s (期望 %-8s) %.2fs%s' %
                      (mark, case['id'], text[:11], got, expected, latency,
                       ' [兜底]' if is_fallback else ''))
                if not ok:
                    _log('FAIL %s text=%r expected=%r got=%r err=%r'
                         % (case['id'], text, expected, got, judge.last_error))
            details.append({
                'repeat': rep, 'id': case['id'], 'text': text,
                'expected': expected, 'got': got,
                'pass': (got == expected) if expected is not None else None,
                'latency_s': round(latency, 3),
                'fallback': is_fallback,
                'variant': case.get('variant', ''),
                'last_error': judge.last_error,
            })
            stats['total'] += 1

    # ---------- 汇总 ----------
    lat = stats['latencies']
    summary = {
        'casefile': os.path.basename(args.casefile),
        'repeat': args.repeat,
        'scored_total': stats['scored'],
        'correct': stats['correct'],
        'accuracy': round(stats['correct'] / stats['scored'], 4) if stats['scored'] else None,
        'fallback_count': stats['fallback'],
        'avg_latency_s': round(sum(lat) / len(lat), 2) if lat else None,
        'max_latency_s': round(max(lat), 2) if lat else None,
        'observation_results': stats['observation'],
    }

    # 分类别准确率
    per_cat = {}
    for d in details:
        exp = d['expected']
        if exp is None:
            continue
        per_cat.setdefault(exp, [0, 0])
        per_cat[exp][1] += 1
        if d['pass']:
            per_cat[exp][0] += 1
    summary['per_category'] = {
        k: {'correct': v[0], 'total': v[1],
            'accuracy': round(v[0] / v[1], 4)} for k, v in per_cat.items()}

    print('\n' + '=' * 62)
    print('汇总：计分 %d 条，正确 %d 条，准确率 %s' %
          (summary['scored_total'], summary['correct'],
           ('%.1f%%' % (summary['accuracy'] * 100)) if summary['accuracy'] is not None else '-'))
    for k, v in summary['per_category'].items():
        print('  %s：%d/%d（%.1f%%）' % (k, v['correct'], v['total'], v['accuracy'] * 100))
    print('兜底触发：%d 次；平均耗时 %.2fs，最长 %.2fs'
          % (summary['fallback_count'], summary['avg_latency_s'], summary['max_latency_s']))
    if stats['observation']:
        print('观察句判定结果：%s' %
              '；'.join('%s->%s' % (o['id'], o['got']) for o in stats['observation']))
    print('=' * 62)

    # ---------- 报告落盘 ----------
    if not os.path.isdir(REPORT_DIR):
        os.makedirs(REPORT_DIR)
    report_path = os.path.join(
        REPORT_DIR, '验证报告_%s.json' % time.strftime('%Y%m%d_%H%M%S'))
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump({'summary': summary, 'details': details}, f,
                  ensure_ascii=False, indent=2)
    print('报告已写入: %s' % report_path)
    _log('完成: 计分%d 正确%d 兜底%d 报告=%s'
         % (summary['scored_total'], summary['correct'],
            summary['fallback_count'], report_path))


if __name__ == '__main__':
    main()
