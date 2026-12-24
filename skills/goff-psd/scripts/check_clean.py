"""Create a pending inspection list or verify a completed visual review for one PSD."""
import argparse
import hashlib
import json
from pathlib import Path


def fingerprint(file):
    h = hashlib.sha256()
    with file.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def inspect(report, review, create=False):
    raw = report.read_bytes()
    data = json.loads(raw.decode('utf-8-sig'))
    if not data.get('structure_pass') or not data.get('toggles') or data.get('roundtrip_changed_pixels') != 0:
        raise ValueError('结构、逐层关图或复原检查未通过，先修复并重新导出')
    if data['reference_kind'] == 'save' and not data['pixel_pass']:
        raise ValueError('存盘复现检查未通过，不能作为目标差异放行')
    root = report.parent.resolve()
    def evidence(name):
        path = (root / name).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError('缺少同版证据文件 ' + name)
        return fingerprint(path)
    if evidence(data['psd_file']) != data['psd_sha256']:
        raise ValueError('PSD 已变化，须重新复开并导出校样')
    checks = []
    for item in data['toggles']:
        row = {k:item[k] for k in ('path','kind','changed_pixels','off','solo') if k in item}
        row['证据散列'] = {item[k]: evidence(item[k]) for k in ('off','solo') if k in item}
        checks.append(row)
    header = {'复核记录':hashlib.sha256(raw).hexdigest(), 'PSD':data['psd_sha256']}
    fields = ('预期露出','实际观察及边缘','移位或依赖检查','处理与复测')
    if create:
        form = dict(header, 各层=[dict(r, **dict.fromkeys(fields,''), 结论='待查') for r in checks],
                    遮挡与嵌套复核='', 像素差异说明='')
        with review.open('x',encoding='utf-8') as out:
            json.dump(form,out,ensure_ascii=False,indent=2)
        return '已建待查表，逐项看图填写。未判定净度。'
    form = json.loads(review.read_text(encoding='utf-8-sig'))
    rows = form['各层']
    if any(form[key] != value for key,value in header.items()) or len(rows) != len(checks):
        raise ValueError('版本或检查数量不符')
    def written(s):
        return isinstance(s,str) and s.strip() not in ('','待查','待修','未核验','通过','无','-')
    for row, expected in zip(rows, checks):
        if (any(row.get(k)!=v for k,v in expected.items()) or row.get('结论')!='通过'
                or not all(written(row.get(k)) for k in fields)):
            raise ValueError('漏项、证据不匹配或仍需返修 ' + ' / '.join(expected['path']))
    if not written(form.get('遮挡与嵌套复核')):
        raise ValueError('须说明多层遮挡和内部结构的检查范围与结果')
    if data['target_pixel_pass'] is False and not written(form.get('像素差异说明')):
        raise ValueError('低于目标，须写明实测值、差异位置和必要清理原因')
    label = {True:'像素目标达到',False:'像素目标未达',None:'无独立目标，仅测存盘'}[data['target_pixel_pass']]
    return '逐层目检记录齐全。' + label + '。脚本不判断视觉自然度。'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('review',type=Path)
    parser.add_argument('--init',action='store_true')
    args = parser.parse_args()
    try:
        print(inspect(args.report,args.review,args.init))
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        parser.exit(1, f'逐层复核未完成 {exc}\n')
