
import warnings
warnings.filterwarnings('ignore')

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as mticker
import seaborn as sns
from pathlib import Path
from scipy import stats
from scipy.stats import kruskal, mannwhitneyu
import itertools

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT        = Path('.')
REDDIT_DIR  = ROOT / 'data' / 'raw' / 'reddit'
STOCKS_DIR  = ROOT / 'data' / 'raw' / 'stocks'
OUT_DIR     = ROOT / 'methodology_figures'
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Style ─────────────────────────────────────────────────────────────────────
sns.set_theme(style='whitegrid', font_scale=1.1)
plt.rcParams.update({
    'savefig.dpi': 300,
    'figure.dpi': 120,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'font.family': 'DejaVu Sans',
})

COUNTRY_COLORS = {
    'india':     '#FF9933',
    'indonesia': '#E63946',
    'vietnam':   '#2DC653',
    'us':        '#3C3B6E',
}
COUNTRIES = ['india', 'indonesia', 'vietnam', 'us']


def save_fig(name, fig=None):
    path = OUT_DIR / f'{name}.png'
    (fig or plt).savefig(path, bbox_inches='tight', dpi=300)
    plt.close('all')
    print(f'  Saved -> {path}')


# ── Load Data ─────────────────────────────────────────────────────────────────
print('Loading data...')
_v2_path = ROOT / 'reddit_data_v2_complete.csv'
_reddit_path = _v2_path if _v2_path.exists() else REDDIT_DIR / 'all_countries_reddit.csv'
print(f'  Using Reddit data: {_reddit_path}')
reddit_df = pd.read_csv(_reddit_path, parse_dates=['created_utc'])
# Timezone-naive for easy merging
reddit_df['date'] = reddit_df['created_utc'].dt.tz_localize(None).dt.normalize()

stock_dfs = {}
for c in COUNTRIES:
    df = pd.read_csv(STOCKS_DIR / f'{c}_stocks.csv', index_col=0, parse_dates=True)
    stock_dfs[c] = df

# Daily market-level data (one row per trading day per country)
daily_market = {}
for c, df in stock_dfs.items():
    dm = df.groupby(df.index).agg(
        daily_return=('market_return', 'first'),
        CSAD=('CSAD', 'mean'),
        volatility_30d=('volatility_30d', 'mean'),
        volume=('Volume', 'sum'),
    ).dropna(subset=['daily_return'])
    daily_market[c] = dm

summary_lines = []   # collect for methodology_statistics_summary.txt



# ── Figure 1: Herding Statistical Test Results ────────────────────────────────
print('\n[1/10] herding_statistical_test_results.png')
summary_lines.append('=' * 70)
summary_lines.append('FIGURE 1: CSAD Herding Regression Results')
summary_lines.append('Model: CSAD_t = α + β₁|R_m,t| + β₂R_m,t² + ε')
summary_lines.append('=' * 70)

herding_rows = []
for c in COUNTRIES:
    dm = daily_market[c]
    if 'CSAD' not in dm.columns or dm['CSAD'].std() == 0:
        herding_rows.append({
            'Country': c.capitalize(), 'n': len(dm),
            'α': np.nan, 'β₁': np.nan, 'β₂': np.nan,
            'β₂ p-value': np.nan, 'R²': np.nan,
            'Significant': 'N/A', 'Interpretation': 'Vietnam: single stock, CSAD≡0'
        })
        summary_lines.append(f'{c.capitalize()}: CSAD is zero (single stock) – regression not applicable')
        continue

    y  = dm['CSAD'].values
    rm = dm['daily_return'].values
    X  = np.column_stack([np.ones(len(rm)), np.abs(rm), rm**2])
    res = np.linalg.lstsq(X, y, rcond=None)
    coeffs = res[0]

    # t-statistics for β₂
    y_hat = X @ coeffs
    resid = y - y_hat
    dof   = len(y) - 3
    mse   = (resid**2).sum() / dof
    XtX_inv = np.linalg.inv(X.T @ X)
    se    = np.sqrt(np.diag(mse * XtX_inv))
    t_stat = coeffs[2] / se[2]
    p_val  = 2 * stats.t.sf(np.abs(t_stat), dof)
    ss_res = (resid**2).sum()
    ss_tot = ((y - y.mean())**2).sum()
    r2     = 1 - ss_res / ss_tot

    sig    = (p_val < 0.05) and (coeffs[2] < 0)
    interp = 'Herding detected' if sig else ('No herding' if p_val >= 0.05 else 'Anti-herding')

    herding_rows.append({
        'Country': c.capitalize(), 'n': len(dm),
        'α':   round(coeffs[0], 5),
        'β₁':  round(coeffs[1], 4),
        'β₂':  round(coeffs[2], 4),
        'β₂ p-value': round(p_val, 4),
        'R²':  round(r2, 4),
        'Significant': 'Yes ✓' if sig else 'No',
        'Interpretation': interp
    })
    summary_lines.append(
        f'{c.capitalize()}: α={coeffs[0]:.5f}, β₁={coeffs[1]:.4f}, β₂={coeffs[2]:.4f}, '
        f'p={p_val:.4f}, R²={r2:.4f} → {interp}'
    )

herding_df = pd.DataFrame(herding_rows)

fig, ax = plt.subplots(figsize=(14, 3.5))
ax.axis('off')

col_labels = ['Country', 'n', 'α', 'β₁', 'β₂', 'β₂ p-value', 'R²', 'Significant?', 'Interpretation']
display_cols = ['Country', 'n', 'α', 'β₁', 'β₂', 'β₂ p-value', 'R²', 'Significant', 'Interpretation']
cell_text = herding_df[display_cols].values.tolist()

# Color rows
row_colors = []
for row in herding_rows:
    pv = row['β₂ p-value']
    b2 = row['β₂']
    if pd.isna(pv):
        row_colors.append(['#f0f0f0'] * len(col_labels))
    elif (not pd.isna(b2)) and b2 < 0 and pv < 0.05:
        row_colors.append(['#ffcccc'] * len(col_labels))   # red = herding
    else:
        row_colors.append(['#ffffff'] * len(col_labels))

tbl = ax.table(cellText=cell_text, colLabels=col_labels,
               cellLoc='center', loc='center',
               cellColours=row_colors)
tbl.auto_set_font_size(False)
tbl.set_fontsize(10)
tbl.scale(1, 1.8)

for j in range(len(col_labels)):
    tbl[(0, j)].set_facecolor('#2c3e50')
    tbl[(0, j)].set_text_props(color='white', fontweight='bold')

ax.set_title('CSAD Herding Regression Results by Country\n'
             'CSAD$_t$ = α + β₁|R$_{m,t}$| + β₂R$_{m,t}$² + ε',
             fontweight='bold', fontsize=13, pad=15)
ax.text(0.5, -0.08,
        '★ Red rows: Negative β₂ with p < 0.05 → herding behavior detected',
        transform=ax.transAxes, ha='center', fontsize=9, style='italic', color='#c0392b')

save_fig('herding_statistical_test_results', fig)


# ── Figure 2: Market Correlation Matrix 
print('[2/10] market_correlation_matrix.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 2: Market Daily Return Correlation Matrix')
summary_lines.append('=' * 70)

# Align on common dates
ret_series = {}
for c, dm in daily_market.items():
    ret_series[c] = dm['daily_return']
ret_df = pd.DataFrame(ret_series).dropna()
ret_df.columns = [c.capitalize() for c in ret_df.columns]

corr_matrix = ret_df.corr()
summary_lines.append(f'Trading days with all markets: {len(ret_df)}')
summary_lines.append('Correlation matrix:')
summary_lines.append(corr_matrix.round(4).to_string())

fig, ax = plt.subplots(figsize=(7, 6))
mask = np.zeros_like(corr_matrix, dtype=bool)
np.fill_diagonal(mask, True)

sns.heatmap(corr_matrix, annot=True, fmt='.3f', cmap='RdBu_r',
            center=0, vmin=-1, vmax=1, ax=ax,
            square=True, linewidths=0.5, linecolor='#cccccc',
            annot_kws={'size': 12, 'weight': 'bold'})
ax.set_title('Cross-Market Daily Return Correlations\n'
             f'(n = {len(ret_df)} common trading days)',
             fontweight='bold', fontsize=13)
ax.set_xticklabels(ax.get_xticklabels(), rotation=30, ha='right')
ax.set_yticklabels(ax.get_yticklabels(), rotation=0)
plt.tight_layout()
save_fig('market_correlation_matrix', fig)


# ── Figure 3: Volatility Regime Comparison 
print('[3/10] volatility_regime_comparison.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 3: CSAD in High vs Low Volatility Regimes (t-tests)')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(1, 4, figsize=(16, 6), sharey=False)

for ax, c in zip(axes, COUNTRIES):
    dm = daily_market[c]
    if dm['CSAD'].std() == 0:
        ax.set_title(f'{c.capitalize()}\n(single stock,\nCSAD≡0)', fontsize=10)
        ax.text(0.5, 0.5, 'N/A', transform=ax.transAxes,
                ha='center', va='center', fontsize=14, color='grey')
        ax.axis('off')
        summary_lines.append(f'{c.capitalize()}: CSAD is zero – skipped')
        continue

    median_vol = dm['volatility_30d'].median()
    high_mask  = dm['volatility_30d'] >= median_vol
    low_mask   = ~high_mask

    high_csad = dm.loc[high_mask, 'CSAD'].dropna()
    low_csad  = dm.loc[low_mask,  'CSAD'].dropna()

    t_stat, p_val = stats.ttest_ind(high_csad, low_csad, equal_var=False)
    summary_lines.append(
        f'{c.capitalize()}: High-vol CSAD={high_csad.mean():.5f} (n={len(high_csad)}), '
        f'Low-vol CSAD={low_csad.mean():.5f} (n={len(low_csad)}), '
        f't={t_stat:.3f}, p={p_val:.4f}'
    )

    bp = ax.boxplot([high_csad, low_csad], labels=['High\nVol', 'Low\nVol'],
                    patch_artist=True, notch=False,
                    medianprops=dict(color='white', linewidth=2.5))
    bp['boxes'][0].set_facecolor(COUNTRY_COLORS[c])
    bp['boxes'][0].set_alpha(0.85)
    bp['boxes'][1].set_facecolor(COUNTRY_COLORS[c])
    bp['boxes'][1].set_alpha(0.40)

    sig_str = f'p = {p_val:.3f}' + (' *' if p_val < 0.05 else '')
    y_top = max(high_csad.quantile(0.75), low_csad.quantile(0.75)) * 1.15
    ax.plot([1, 1, 2, 2], [y_top * 0.95, y_top, y_top, y_top * 0.95],
            lw=1.2, color='#333333')
    ax.text(1.5, y_top * 1.01, sig_str, ha='center', va='bottom', fontsize=9,
            color='#c0392b' if p_val < 0.05 else '#555555')

    n_h, n_l = len(high_csad), len(low_csad)
    ax.set_title(f'{c.capitalize()}\n(n_high={n_h}, n_low={n_l})',
                 fontweight='bold', fontsize=11)
    ax.set_ylabel('CSAD')

fig.suptitle('CSAD in High vs Low Volatility Regimes\n'
             'Welch t-test (* p < 0.05)',
             fontsize=13, fontweight='bold', y=1.02)
plt.tight_layout()
save_fig('volatility_regime_comparison', fig)


# ── Figure 4: Market Variables Correlation by Country
print('[4/10] market_vars_correlation_by_country.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 4: Within-Country Market Variable Correlations')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(2, 2, figsize=(14, 11))

for ax, c in zip(axes.flat, COUNTRIES):
    dm = daily_market[c]
    cols = {'daily_return': 'Daily Return', 'CSAD': 'CSAD',
            'volatility_30d': '30d Volatility', 'volume': 'Volume'}
    avail = {k: v for k, v in cols.items() if k in dm.columns and dm[k].std() > 0}
    sub = dm[list(avail.keys())].rename(columns=avail).dropna()
    corr = sub.corr()
    summary_lines.append(f'\n{c.capitalize()} (n={len(sub)}):')
    summary_lines.append(corr.round(4).to_string())

    sns.heatmap(corr, annot=True, fmt='.3f', cmap='coolwarm',
                center=0, vmin=-1, vmax=1, ax=ax, square=True,
                linewidths=0.5, annot_kws={'size': 10})
    n_note = ''
    if c in ('vietnam', 'indonesia'):
        n = len(sub)
        n_note = f' *n={n}'
    ax.set_title(f'{c.capitalize()}{n_note}', fontweight='bold', fontsize=12)
    ax.tick_params(axis='x', rotation=30)

if any(c in ('vietnam', 'indonesia') for c in COUNTRIES):
    fig.text(0.5, 0.01,
             '* Indonesia and Vietnam have limited sample sizes — interpret correlations with caution',
             ha='center', fontsize=9, style='italic', color='#7f8c8d')

fig.suptitle('Within-Country Market Variable Correlations\n'
             '(Daily Return, CSAD, 30d Volatility, Volume)',
             fontsize=13, fontweight='bold')
plt.tight_layout(rect=[0, 0.03, 1, 0.97])
save_fig('market_vars_correlation_by_country', fig)



# PART 2: REDDIT-MARKET RELATIONSHIP TESTS


# ── Build daily Reddit aggregations 
def daily_reddit(country):
    sub = reddit_df[reddit_df['country'] == country].copy()
    sub['date'] = sub['date'].dt.normalize()
    agg = sub.groupby('date').agg(
        daily_post_volume=('post_id', 'count'),
        avg_daily_score=('score', 'mean'),
        avg_daily_comments=('num_comments', 'mean'),
        avg_upvote_ratio=('upvote_ratio', 'mean'),
    ).reset_index()
    return agg

# ── Figure 5: Reddit-Market Correlation Matrix
print('[5/10] reddit_market_correlation_matrix.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 5: Reddit–Market Correlation Matrices (Pearson, * p<0.05)')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(2, 2, figsize=(16, 13))

for ax, c in zip(axes.flat, COUNTRIES):
    rd_agg = daily_reddit(c)
    dm = daily_market[c].reset_index()
    dm.rename(columns={dm.columns[0]: 'date'}, inplace=True)
    dm['date'] = pd.to_datetime(dm['date']).dt.normalize()
    merged = pd.merge(rd_agg, dm, on='date', how='inner')

    if len(merged) < 5:
        ax.set_title(f'{c.capitalize()} - insufficient overlap (n={len(merged)})')
        ax.axis('off')
        summary_lines.append(f'{c.capitalize()}: only {len(merged)} overlapping days - skipped')
        continue

    reddit_cols = ['daily_post_volume', 'avg_daily_score', 'avg_daily_comments']
    market_cols = ['daily_return', 'CSAD', 'volatility_30d']
    all_cols    = [col for col in reddit_cols + market_cols if col in merged.columns]
    sub = merged[all_cols].dropna()

    corr_vals = sub.corr()
    n = len(sub)

    # Compute p-values
    pval_mat = pd.DataFrame(np.ones((len(all_cols), len(all_cols))),
                            index=all_cols, columns=all_cols)
    for r1, r2 in itertools.combinations(all_cols, 2):
        _, pv = stats.pearsonr(sub[r1], sub[r2])
        pval_mat.loc[r1, r2] = pv
        pval_mat.loc[r2, r1] = pv

    # Annot with asterisk
    annot = corr_vals.copy().astype(str)
    for r1 in all_cols:
        for r2 in all_cols:
            val = corr_vals.loc[r1, r2]
            pv  = pval_mat.loc[r1, r2]
            star = '*' if pv < 0.05 else ''
            annot.loc[r1, r2] = f'{val:.2f}{star}'

    rename = {
        'daily_post_volume': 'Post Vol',
        'avg_daily_score':   'Avg Score',
        'avg_daily_comments':'Avg Cmts',
        'daily_return':      'Return',
        'CSAD':              'CSAD',
        'volatility_30d':    '30d Vol',
    }
    corr_vals = corr_vals.rename(index=rename, columns=rename)
    annot     = annot.rename(index=rename, columns=rename)

    sns.heatmap(corr_vals, annot=annot, fmt='', cmap='RdBu_r',
                center=0, vmin=-1, vmax=1, ax=ax, square=True,
                linewidths=0.5, annot_kws={'size': 10})

    n_note = f' *n={n}' if c in ('vietnam', 'indonesia') else f' (n={n})'
    ax.set_title(f'{c.capitalize()}{n_note}', fontweight='bold', fontsize=12)
    ax.tick_params(axis='x', rotation=30)

    summary_lines.append(f'\n{c.capitalize()} (n={n} overlapping days):')
    for r1 in reddit_cols:
        if r1 not in sub.columns:
            continue
        for r2 in market_cols:
            if r2 not in sub.columns:
                continue
            r, pv = stats.pearsonr(sub[r1], sub[r2])
            summary_lines.append(f'  {r1} vs {r2}: r={r:.4f}, p={pv:.4f}{"  *" if pv<0.05 else ""}')

fig.suptitle('Reddit Metrics vs Market Variables — Correlation Matrices\n'
             '(* = p < 0.05)',
             fontsize=13, fontweight='bold')
plt.tight_layout(rect=[0, 0, 1, 0.97])
save_fig('reddit_market_correlation_matrix', fig)


# ── Figure 6: Reddit Volume vs Volatility Scatter 
print('[6/10] reddit_volume_vs_volatility_scatter.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 6: Reddit Post Volume vs Market Volatility (Scatter + OLS)')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(2, 2, figsize=(14, 10))

for ax, c in zip(axes.flat, COUNTRIES):
    rd_agg = daily_reddit(c)
    dm = daily_market[c].reset_index()
    dm.rename(columns={dm.columns[0]: 'date'}, inplace=True)
    dm['date'] = pd.to_datetime(dm['date']).dt.normalize()
    merged = pd.merge(rd_agg, dm, on='date', how='inner').dropna(
        subset=['daily_post_volume', 'volatility_30d'])

    n = len(merged)
    n_label = f'n={n}' + (' *' if c in ('vietnam', 'indonesia') else '')
    ax.scatter(merged['daily_post_volume'], merged['volatility_30d'] * 100,
               color=COUNTRY_COLORS[c], alpha=0.6, s=40, edgecolors='none')

    if n >= 5:
        slope, intercept, r, pv, _ = stats.linregress(
            merged['daily_post_volume'], merged['volatility_30d'] * 100)
        x_range = np.linspace(merged['daily_post_volume'].min(),
                              merged['daily_post_volume'].max(), 100)
        ax.plot(x_range, slope * x_range + intercept, 'k--', linewidth=1.5)
        ax.text(0.97, 0.95, f'R² = {r**2:.3f}\np = {pv:.3f}',
                transform=ax.transAxes, ha='right', va='top', fontsize=10,
                bbox=dict(boxstyle='round,pad=0.3', facecolor='wheat', alpha=0.7))
        summary_lines.append(
            f'{c.capitalize()}: slope={slope:.4f}, R²={r**2:.4f}, p={pv:.4f} ({n_label})')
    else:
        summary_lines.append(f'{c.capitalize()}: n={n} – too few points for regression')

    ax.set_title(f'{c.capitalize()} ({n_label})', fontweight='bold')
    ax.set_xlabel('Daily Reddit Post Count')
    ax.set_ylabel('30d Volatility (%)')

fig.suptitle('Reddit Post Volume vs Market Volatility\n'
             'Tests: Does social media spike during volatile periods?',
             fontsize=13, fontweight='bold')
plt.tight_layout(rect=[0, 0, 1, 0.96])
save_fig('reddit_volume_vs_volatility_scatter', fig)


# ── Figure 7: Engagement Statistical Comparison 
print('[7/10] engagement_statistical_comparison.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 7: Reddit Engagement by Country — Kruskal-Wallis + Post-hoc')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(1, 2, figsize=(14, 7))

for ax, metric, label in zip(axes, ['score', 'num_comments'], ['Score', 'Comments']):
    groups = []
    group_labels = []
    for c in COUNTRIES:
        vals = reddit_df[reddit_df['country'] == c][metric].dropna().values
        groups.append(vals)
        group_labels.append(f'{c.capitalize()}\n(n={len(vals)})')

    # Kruskal-Wallis
    h_stat, p_kw = kruskal(*groups)
    summary_lines.append(f'\n{label} – Kruskal-Wallis: H={h_stat:.3f}, p={p_kw:.4e}')

    bp = ax.boxplot(groups, labels=group_labels, patch_artist=True,
                    medianprops=dict(color='white', linewidth=2),
                    showfliers=False)
    for patch, c in zip(bp['boxes'], COUNTRIES):
        patch.set_facecolor(COUNTRY_COLORS[c])
        patch.set_alpha(0.80)

    ax.set_title(f'Reddit {label} by Country\n'
                 f'Kruskal-Wallis H={h_stat:.2f}, p={p_kw:.2e}',
                 fontweight='bold', fontsize=11)
    ax.set_ylabel(label)

    # Post-hoc pairwise Mann-Whitney (Bonferroni corrected)
    pairs = list(itertools.combinations(range(len(COUNTRIES)), 2))
    alpha_corrected = 0.05 / len(pairs)
    y_max_list = [np.percentile(g, 75) + 1.5 * (np.percentile(g, 75) - np.percentile(g, 25))
                  for g in groups]
    bracket_y = max(y_max_list) * 1.05

    for (i, j) in pairs:
        u, pv_mw = mannwhitneyu(groups[i], groups[j], alternative='two-sided')
        sig = pv_mw < alpha_corrected
        summary_lines.append(
            f'  {COUNTRIES[i].capitalize()} vs {COUNTRIES[j].capitalize()}: '
            f'U={u:.0f}, p={pv_mw:.4f}{"  ***" if sig else ""}')
        if sig:
            x1, x2 = i + 1, j + 1
            bracket_y *= 1.12
            ax.plot([x1, x1, x2, x2],
                    [bracket_y * 0.98, bracket_y, bracket_y, bracket_y * 0.98],
                    lw=1.2, c='#333333')
            ax.text((x1 + x2) / 2, bracket_y * 1.005, '***',
                    ha='center', va='bottom', fontsize=11, color='#c0392b')

fig.suptitle('Reddit Engagement Distribution by Country\n'
             '(Boxes show IQR; outliers hidden; *** = Bonferroni-corrected p < 0.05)',
             fontsize=13, fontweight='bold')
plt.tight_layout(rect=[0, 0, 1, 0.95])
save_fig('engagement_statistical_comparison', fig)


# PART 3: TEMPORAL ALIGNMENT & DATA QUALITY

# ── Figure 8: Temporal Coverage Check
print('[8/10] temporal_coverage_check.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 8: Temporal Coverage Check — Reddit vs Market')
summary_lines.append('=' * 70)

fig, axes = plt.subplots(4, 1, figsize=(15, 14), sharex=False)

PLOT_START = pd.Timestamp('2025-03-01')
PLOT_END   = pd.Timestamp('2026-12-31')

for ax, c in zip(axes, COUNTRIES):
    rd_agg = daily_reddit(c).set_index('date').sort_index()
    rd_agg = rd_agg[(rd_agg.index >= PLOT_START) & (rd_agg.index <= PLOT_END)]
    dm = daily_market[c].sort_index()
    dm = dm[(dm.index >= PLOT_START) & (dm.index <= PLOT_END)]

    color_rd = COUNTRY_COLORS[c]
    color_mkt = '#888888'

    ax2 = ax.twinx()

    ax.bar(rd_agg.index, rd_agg['daily_post_volume'],
           color=color_rd, alpha=0.55, width=1, label='Reddit Posts')
    ax2.plot(dm.index, dm['volatility_30d'] * 100,
             color=color_mkt, linewidth=1.5, alpha=0.85, label='30d Volatility (%)')

    ax.set_ylabel('Reddit Posts / day', color=color_rd, fontsize=9)
    ax2.set_ylabel('30d Volatility (%)', color=color_mkt, fontsize=9)
    ax.tick_params(axis='y', labelcolor=color_rd)
    ax2.tick_params(axis='y', labelcolor=color_mkt)

    n_rd = reddit_df[reddit_df['country'] == c].shape[0]
    n_mkt = len(dm)
    title = f'{c.capitalize()} — Reddit n={n_rd}, Market n={n_mkt} trading days'
    if c in ('vietnam', 'indonesia'):
        title += f'  (enhanced v2 dataset)'
    ax.set_title(title, fontweight='bold', fontsize=11)

    lines1, lab1 = ax.get_legend_handles_labels()
    lines2, lab2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, lab1 + lab2, loc='upper left', fontsize=8)

    summary_lines.append(
        f'{c.capitalize()}: Reddit dates {rd_agg.index.min().date()} to {rd_agg.index.max().date()} '
        f'| Market dates {dm.index.min().date()} to {dm.index.max().date()}'
    )

fig.suptitle('Temporal Coverage: Reddit Activity vs Market Volatility\n'
             '(Verifies both datasets cover the same study period)',
             fontsize=13, fontweight='bold')
plt.tight_layout(rect=[0, 0, 1, 0.97])
save_fig('temporal_coverage_check', fig)


# ── Figure 9: Data Availability Matrix 
print('[9/10] data_availability_matrix.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 9: Reddit Data Availability by Country and Week')
summary_lines.append('=' * 70)

reddit_df['week'] = reddit_df['date'].dt.to_period('W').dt.start_time

all_weeks = sorted(reddit_df['week'].unique())
avail_matrix = pd.DataFrame(index=[c.capitalize() for c in COUNTRIES],
                             columns=all_weeks, dtype=float)
avail_matrix[:] = 0.0

for c in COUNTRIES:
    sub = reddit_df[reddit_df['country'] == c]
    wk_counts = sub.groupby('week').size()
    for wk, cnt in wk_counts.items():
        if wk in avail_matrix.columns:
            avail_matrix.loc[c.capitalize(), wk] = cnt

avail_matrix = avail_matrix.astype(float)

# Format week labels
week_labels = [str(w.date()) for w in avail_matrix.columns]

fig, ax = plt.subplots(figsize=(18, 4))
im = ax.imshow(avail_matrix.values, aspect='auto', cmap='YlOrRd',
               interpolation='nearest')
plt.colorbar(im, ax=ax, label='Reddit posts per week', shrink=0.8)

ax.set_xticks(range(len(all_weeks)))
ax.set_xticklabels(week_labels, rotation=60, ha='right', fontsize=7)
ax.set_yticks(range(4))
ax.set_yticklabels(avail_matrix.index, fontsize=12)
ax.set_title('Reddit Data Availability by Country and Week\n'
             '(Color intensity = posts per week; white = no data)',
             fontweight='bold', fontsize=13)
ax.set_xlabel('Week starting date')

for i, c in enumerate(COUNTRIES):
    total = int(avail_matrix.loc[c.capitalize()].sum())
    n_weeks = int((avail_matrix.loc[c.capitalize()] > 0).sum())
    summary_lines.append(f'{c.capitalize()}: {total} posts across {n_weeks} weeks')
    if c in ('vietnam', 'indonesia'):
        ax.annotate(f'*n={total}', xy=(len(all_weeks) - 1, i),
                    xytext=(len(all_weeks) + 0.5, i),
                    fontsize=9, color='#c0392b', va='center')

fig.text(0.5, -0.04,
         '* Indonesia and Vietnam have very sparse coverage — limited power for temporal analyses',
         ha='center', fontsize=9, style='italic', color='#7f8c8d')

plt.tight_layout()
save_fig('data_availability_matrix', fig)


# PART 4: FEATURE ENGINEERING FOR MODELING

# ── Figure 10: Comprehensive Feature Correlation Matrix
print('[10/10] feature_correlation_full.png')
summary_lines.append('\n' + '=' * 70)
summary_lines.append('FIGURE 10: Full Feature Correlation Matrix (All Countries Pooled)')
summary_lines.append('=' * 70)

rows_all = []
for c in COUNTRIES:
    rd_agg = daily_reddit(c)
    dm = daily_market[c].reset_index()
    dm.rename(columns={dm.columns[0]: 'date'}, inplace=True)
    dm['date'] = pd.to_datetime(dm['date']).dt.normalize()
    merged = pd.merge(rd_agg, dm, on='date', how='inner')
    merged['country'] = c
    rows_all.append(merged)

all_features = pd.concat(rows_all, ignore_index=True)

feature_cols = {
    'daily_return':       'Return',
    'CSAD':               'CSAD',
    'volatility_30d':     '30d Vol',
    'daily_post_volume':  'Post Vol',
    'avg_daily_score':    'Avg Score',
    'avg_daily_comments': 'Avg Cmts',
    'avg_upvote_ratio':   'Upvote Ratio',
}
avail_feat = {k: v for k, v in feature_cols.items()
              if k in all_features.columns and all_features[k].std() > 0}

feat_df = all_features[list(avail_feat.keys())].rename(columns=avail_feat).dropna()
corr_full = feat_df.corr()
n_total = len(feat_df)

summary_lines.append(f'Pooled sample for feature correlation: n={n_total} row-days')
summary_lines.append(corr_full.round(4).to_string())

# Flag multicollinearity (|r| > 0.7 between different features)
summary_lines.append('\nMulticollinearity flags (|r| > 0.7):')
found_mc = False
for r1, r2 in itertools.combinations(corr_full.columns, 2):
    r = corr_full.loc[r1, r2]
    if abs(r) > 0.7:
        summary_lines.append(f'  {r1} ↔ {r2}: r = {r:.4f}  ← consider dropping one')
        found_mc = True
if not found_mc:
    summary_lines.append('  None detected (all pairwise |r| ≤ 0.7)')

fig, ax = plt.subplots(figsize=(9, 8))
mask = np.zeros_like(corr_full, dtype=bool)
np.fill_diagonal(mask, False)

sns.heatmap(corr_full, annot=True, fmt='.2f', cmap='coolwarm',
            center=0, vmin=-1, vmax=1, ax=ax, square=True,
            linewidths=0.5, annot_kws={'size': 10})
ax.set_title(f'Comprehensive Feature Correlation Matrix\n'
             f'(All countries pooled, n={n_total} row-days)\n'
             f'Identifies multicollinearity for feature selection',
             fontweight='bold', fontsize=12)
ax.set_xticklabels(ax.get_xticklabels(), rotation=35, ha='right')
ax.set_yticklabels(ax.get_yticklabels(), rotation=0)
plt.tight_layout()
save_fig('feature_correlation_full', fig)


# Summary text file

summary_path = OUT_DIR / ('methodology_statistics_summary_v2.txt'
                           if _v2_path.exists() else 'methodology_statistics_summary.txt')
with open(summary_path, 'w', encoding='utf-8') as f:
    f.write('METHODOLOGY STATISTICS SUMMARY\n')
    f.write('DAT-490 Capstone — Social Media & Stock Market Herding\n')
    f.write(f'Generated: methodology_figures/generate_methodology_figures.py\n')
    f.write('=' * 70 + '\n\n')
    f.write('\n'.join(summary_lines))
    f.write('\n\n' + '=' * 70 + '\n')
    f.write('DATA NOTES\n')
    f.write('=' * 70 + '\n')
    f.write('Vietnam: Only 1 stock in dataset → CSAD is identically 0 → herding\n')
    f.write('  regression not applicable.\n')
    f.write('Indonesia: Reddit sample expanded to 1,091 posts (93 overlapping days).\n')
    f.write('Vietnam: Reddit sample expanded to 1,940 posts (91 overlapping days).\n')
    f.write('  Correlations are now statistically interpretable for Indonesia and Vietnam.\n')
    f.write('Reddit date range extends beyond market data range; only overlapping\n')
    f.write('  dates are used in cross-dataset analyses.\n')

print(f'\nSaved -> {summary_path}')
print('\nAll 10 figures and summary file generated successfully.')
