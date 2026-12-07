"""Calendar and fixed task-profile definitions used in the historical analysis.

The calling module supplies the documented reference arrays and constants.
"""

def md364(y):
    md = [31, 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28,
          31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    md[11] -= sum(md) - 364
    return np.array(md, dtype=float)

def cnt_of(y):
    md = md364(y)
    cum = np.concatenate([[0], np.cumsum(md)])
    cnt = np.zeros((52, 12))
    for w in range(52):
        for d in range(7 * w, 7 * w + 7):
            cnt[w, int(np.searchsorted(cum, d, side="right")) - 1] += 1
    return cnt

def build_plan(train_years):
    years = list(train_years)
    idx = [YI23[y] for y in years]
    m_sup = np.zeros((len(years), 12))
    for k, y in enumerate(years):
        m_sup[k] = (cnt_of(y) / 7.0).T @ nat[YI23[y]]
    share = m_sup.mean(axis=0)
    share = share / share.sum()
    Lm = share * 50.0 * B
    md_mean = np.mean([md364(y) for y in years], axis=0)
    cnt_avg = np.mean([cnt_of(y) for y in years], axis=0)
    L52 = (Lm[None, :] * cnt_avg / md_mean[None, :]).sum(axis=1)
    Lv = np.zeros(52)
    Lv[:NI] = L52[:NI] * (50.0 * B / L52[:NI].sum())
    sub = bal[idx]
    annv = sub.sum(axis=(1, 3))
    w_ = annv.mean(axis=0) / annv.mean(axis=0).sum()
    mon_hub = np.zeros((12, NH))
    for m in range(1, 13):
        sel = MON_OF_W == m
        mon_hub[m - 1] = sub[:, sel, :, :].sum(axis=(0, 1, 3))
    g_mon = mon_hub / mon_hub.sum(axis=1, keepdims=True)
    gmat = g_mon[MON_OF_W - 1]
    return Lv, gmat, w_
