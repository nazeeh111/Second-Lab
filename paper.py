"""Regenerate paper tables, figures and machine-readable evidence from the public study."""
import argparse
import csv
import os
import re
from pathlib import Path

import numpy as np

import analysis
from evaluator import ARMS, canonical, digest, filehash, read, require
import replay
import trial

LABEL = dict(native='Native', xfactor='X-Factor', design='Design', physics='Physics')
FAMILY = dict(null='Null', orifice='Orifice', intermediate='Intermediate', artifact='Compound')
INK, BLUE, RUST, MUTE = '#142937', '#005F8A', '#B63E0A', '#586873'
GRID = '#D4DFE3'
STYLE = {'font.family':'DejaVu Sans', 'text.color':INK, 'axes.labelcolor':INK,
         'xtick.color':INK, 'ytick.color':INK, 'axes.edgecolor':MUTE, 'font.size':9,
         'axes.spines.top':False, 'axes.spines.right':False, 'pdf.fonttype':42,
         'axes.titleweight':'bold', 'axes.titlesize':10}
METADATA = {'Creator':None, 'Producer':None, 'CreationDate':None, 'ModDate':None}


def save(plt, fig, out, name):
    fig.savefig(out / (name + '.pdf'), metadata=METADATA)
    fig.savefig(out / (name + '.png'), dpi=220, metadata={'Software':None})
    plt.close(fig)


def csvfile(path, header, rows):
    with path.open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(header)
        w.writerows(rows)


def revision_rows():
    return [(c, p, a, item['responses'][a]['revision'])
            for c, history in replay.committed()['cases'].items()
            for p, item in history.items() for a in ARMS]


def tables(task, curves, observations, rows, panels, revisions):
    """The four public tables, independent of any graphics or TeX installation."""
    metrics = ('case', 'chooser', 'interpreter', 'probe', 'cost', 'nll', 'rmse_db',
               'coverage90', 'width90_db', 'transfer_nll')
    yield 'cells.csv', metrics, ([row[k] for k in metrics] for row in rows)
    fields = ['Hz'] + [f'{g}_{s}_dB' for g in ('anchor', 'probe', 'short')
                       for s in ('physical', 'corrected', 'simulation')]
    columns = [v for pair, points in zip(curves, observations, strict=True) for v in (*pair, points)]
    yield 'curves.csv', fields, zip(task['hz'], *columns, strict=True)
    effects = analysis.raw_effects(panels)
    yield 'paired.csv', ['panel', *effects], zip(range(len(panels)), *effects.values(), strict=True)
    yield 'revisions.csv', ['case', 'probe', 'interpreter', 'revision'], revisions


def response_figure(plt, out, t, curves, observations):
    hz = np.asarray(t['hz'])
    fig, axes = plt.subplots(1, 3, figsize=(8.5, 3.27), sharey=True)
    fig.subplots_adjust(left=.083, right=.993, bottom=.29, top=.86, wspace=.12)
    for i, (ax, models, y, title) in enumerate(zip(
            axes, curves, observations, ['A   Start, 20 mm', 'B   Probe, 4 mm', 'C   Target, 8 mm'])):
        ax.set_title(title, loc='left', pad=8)
        ax.grid(axis='y', color=GRID, lw=.7)
        ax.set_axisbelow(True)
        ax.set(xlim=(75, 525), ylim=(-23, 25), xticks=[100,200,300,400,500],
               xlabel='Frequency (Hz)')
        ax.tick_params(axis='both', labelsize=8, length=3, pad=3)
        ax.plot(hz, models[0], color=BLUE, lw=2, label='Fitted scale, L')
        ax.plot(hz, models[1], color=RUST, lw=1.7, ls=(0, (4, 2.4)), label='Fitted scale, L + 1.7r')
        ax.scatter(hz, y, c=INK, s=4, linewidths=0, zorder=4, label='Simulation (mean of five in C)')
        if i == 1:
            for line, color in zip(models, [BLUE,RUST]):
                x = hz[np.argmax(line)]
                ax.annotate(f'{x} Hz', xy=(x,max(line)), xytext=(0,5),
                            textcoords='offset points', ha='center', color=color,
                            fontsize=8, fontweight='bold')
    axes[0].set_ylabel('Pressure ratio (dB)')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', ncol=3, frameon=False,
               columnspacing=1.55, handletextpad=.6, markerscale=1.8, fontsize=9)
    save(plt, fig, out, 'response')


def paired_figure(plt, out, panels):
    values = analysis.raw_effects(panels)
    comparisons = ['xfactor_minus_native', 'xfactor_minus_native_p3']
    captions = ['4 mm plate', '18 mm bore']
    colors = [BLUE, RUST]
    fig, ax = plt.subplots(figsize=(8.5, 2.75))
    fig.subplots_adjust(left=.155, right=.966, bottom=.24, top=.8)
    ax.axvline(0, color=INK, lw=1, zorder=1)
    low = min(0., min(min(values[k]) for k in comparisons))
    high = max(0., max(max(values[k]) for k in comparisons))
    stretch = (high-low)*.065
    ax.set(xlim=(low-stretch,high+stretch), ylim=(-.58,1.58), yticks=[1,0],
           yticklabels=captions, xlabel='X-Factor minus native log loss (nats)')
    ax.grid(axis='x', color=GRID, lw=.65)
    ax.set_axisbelow(True)
    ax.tick_params(axis='y', length=0, pad=6)
    ax.spines['left'].set_visible(False)
    ax.text(0,1.13,'Each point is one four-case panel', color=MUTE, transform=ax.transAxes,
            ha='left', va='center', fontsize=9)
    ax.text(1,1.13,'Diamond and bars show the mean ± 2 Monte Carlo SE', color=MUTE,
            transform=ax.transAxes, ha='right', va='center', fontsize=9)
    for k, c, level in zip(comparisons, colors, (1,0)):
        # A deterministic vertical offset separates nearby points and carries no data.
        vals = values[k]
        summary = analysis.between(vals)
        m, se = summary['mean'], summary['se']
        offsets = np.sin(2.4*np.arange(len(vals))) * .115
        ax.scatter(vals, level + offsets, color=c, s=15, alpha=.72, linewidths=0)
        ax.errorbar(m, level-.28, xerr=2*se, marker='D', markersize=5, color=INK,
                    linewidth=1.4, capsize=3)
    save(plt, fig, out, 'paired')


def tab(items):
    return '\n'.join(' & '.join(map(str, row)) + r' \\' for row in items)


def tex_data(info, stats, blind, revisions):
    def matrix(data):
        return tab([LABEL[a], *[f"{data['matrix'][a][b]:.3f}" for b in ARMS]] for a in ARMS)
    def main(data, mc=False):
        lines = []
        for a in ARMS:
            r = data['diagonal'][a]
            lines.append([LABEL[a], f"{r['nll']:.3f}", *([f"{r['nll_se']:.3f}"] if mc else []),
                          f"{r['rmse_db']:.3f}", f"{100*r['coverage90']:.1f}",
                          f"{r['width90_db']:.2f}", f"{r['A']:.3f}",
                          f"{r['B']:.3f}", f"{r['transfer_nll']:+.3f}"])
        return tab(lines)
    fit = tab([c, *[f"{info['fixed'][c][a]:.3f}" for a in ('0','1.5','1.6434','1.7')],
               f"{info['revised'][c]:.3f}"] for c in ('J','K','M'))
    family = tab([FAMILY[k], *[f"{stats['families'][k][a]['nll']:.3f}" for a in ARMS]]
                 for k in trial.FAMILIES)
    effects = stats['effects']
    def effect(key):
        item = effects[key]
        return f"{item['mean']:+.3f}" + r'\pm' + f"{item['se']:.3f}"
    receipt = read('release/receipt.json')
    native = {c: text for c, p, model, text in revisions if p == 'p1' and model == 'native'}
    correction = re.search(r'posterior mean k = ([0-9]+\.[0-9]+)', native['J']).group(1)
    retention = re.search(r'probability ([0-9]+\.[0-9]+) on physical', native['K']).group(1)
    numbers = dict(AnchorF=f"{info['f']:.2f}", AnchorQ=f"{info['q']:.2f}",
                   JCorrection=correction, KRetention=retention,
                   AnchorGain=f"{info['gain']:.3f}", AnchorRMS=f"{info['residual']:.3f}",
                   Gap=f"{info['limits']['rms_separation_db']:.3f}",
                   Radius=f"{info['limits']['worst_case_radius_db']:.3f}",
                   MaxSD=f"{info['limits']['max_projected_sd_db']:.3f}",
                   ReservedSD=f"{info['reserved']['max_projected_sd_db']:.3f}",
                   SampleLimit=f"{info['sample_sd_limit']:.3f}",
                   UnseenGap=f"{info['target_gap']:.3f}", PublicRows=main(info),
                   Exchange=matrix(info), FixedRows=fit, PanelRows=main(stats, True),
                   FamilyRows=family, TrialRows=main(blind), PanelMatrix=matrix(stats),
                   TrialMatrix=matrix(blind), DiffShort=effect('xfactor_minus_native'),
                   DiffWide=effect('xfactor_minus_native_p3'),
                   RefTime=receipt['created'][:19].replace('T',' '),
                   LockTime=read('blind/receipt.json')['created'][:19].replace('T',' '),
                   DrawTime=blind['draw_utc'][:19].replace('T',' '),
                   RefID=receipt['sha256'][:16], LockID=blind['lock'][:16])
    for p, s in info['probe_gaps'].items():
        numbers['Gap' + chr(64+int(p[1:]))] = f'{s:.3f}'
    return ''.join(r'\newcommand{'+chr(92)+key+'}{'+value+'}\n'
                   for key, value in numbers.items())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--panels', type=Path, default=Path('study/panels.json'))
    p.add_argument('--out', type=Path, default=Path('paper'))
    args = p.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    info, task, curves, observations, rows = analysis.reference()
    panels, stats = analysis.load(args.panels)
    receipts = read('study/receipts.json')
    blind = trial.public_check(Path('blind'), receipts['lock'], receipts['draw'], receipts['report'])
    require(receipts['plan'] == digest(read('blind/plan.json')), 'unexpected plan')
    # Import the renderer only when actually producing figures.
    os.environ['MPL_IGNORE_SYSTEM_FONTS'] = '1'
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    revisions = revision_rows()
    for filename, header, records in tables(task, curves, observations, rows, panels, revisions):
        csvfile(out / filename, header, records)
    with plt.rc_context(STYLE):
        response_figure(plt, out, task, curves, observations)
        paired_figure(plt, out, panels)
    (out / 'data.tex').write_text(tex_data(info, stats, blind, revisions))
    data = dict(reference=info, sensitivity=stats, blind=blind,
                source=dict(reference=replay.SL1, panels=filehash(args.panels),
                            receipt=filehash('study/receipts.json')))
    (out / 'results.json').write_bytes(canonical(data)+b'\n')
    print(f"Reproduced {len(rows)} reference cells, {len(panels)} sensitivity panels "
          "and the published blind summary.")


if __name__ == '__main__':
    main()
