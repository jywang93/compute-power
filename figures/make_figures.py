"""Draw the five quantitative manuscript figures from the supplied source tables."""
from pathlib import Path
import argparse
import hashlib
import json
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
DATA = HERE / "source_data"
HUBS = ["Beijing–Tianjin–Hebei", "Inner Mongolia", "Gansu", "Ningxia", "Chengdu–Chongqing", "Guizhou", "Yangtze River Delta", "Guangdong–HK–Macao"]
# Keep archived table keys unchanged; use the manuscript name only for display.
HUB_LABELS = ["Greater Bay Area" if h == "Guangdong–HK–Macao" else h for h in HUBS]
SOURCES = ["Wind", "Solar PV", "Inflow-based hydro"]
YEARS = np.arange(1951, 2026)
REF_YEARS = (YEARS >= 1991) & (YEARS <= 2020)
RULES = ["Local · same-week", "Pooled · same-week", "Local · deferral", "Pooled · deferral"]

# One semantic palette across the article: blue = spatial sharing; teal =
# preserved common-year structure / combined flexibility; ochre = deferral;
# warm brown = regionally reassigned years. Orange is reserved for shortfall.
INK, SLATE, GRID = "#20394E", "#506574", "#DFE6EA"
BLUE, COPPER, TEAL, GOLD = "#547F9A", "#C77C57", "#248E89", "#D2AF65"
ORANGE, PALE_TEAL, PALE_BLUE = "#AD5734", "#C3E2DB", "#DFEAF0"
COPPER_TEXT, TEAL_TEXT = "#875338", "#176B68"
# RED is retained only for the separately callable legacy abstract.
RED = COPPER
LILAC = "#786B8D"
POLICIES = [INK, BLUE, "#A7843E", TEAL]
POLICY_LINES = ["-", (0, (5, 2)), (0, (4, 1.6, 1.1, 1.6)), (0, (1.4, 1.3))]
for font_file in (HERE / "fonts").glob("Roboto-*.ttf"):
    font_manager.fontManager.addfont(font_file)
# At the official 6.27-inch text width, this 7.45-inch artwork is scaled
# by 0.842. A minimum source size of 8.1 pt therefore remains 6.82 pt.
RC = {"font.family": "Roboto", "font.size": 8.5, "axes.labelsize": 8.5,
      "xtick.labelsize": 8.2, "ytick.labelsize": 8.2, "axes.edgecolor": "#8A9AA2",
      "axes.labelcolor": INK, "xtick.color": SLATE, "ytick.color": SLATE,
      "text.color": INK, "axes.linewidth": .65, "xtick.major.size": 3,
      "ytick.major.size": 3, "xtick.major.width": .6, "ytick.major.width": .6,
      "legend.fontsize": 8.2, "savefig.facecolor": "white", "pdf.fonttype": 42,
      "svg.fonttype": "none", "axes.spines.top": False, "axes.spines.right": False}
mpl.rcParams.update(RC)


def frame(ax, letter, title, title_x=.0):
    ax.text(title_x, 1.065, letter, size=11, color=TEAL_TEXT, weight="bold", transform=ax.transAxes,
            ha="left", va="bottom", clip_on=False)
    ax.annotate(title, (title_x, 1.065), xycoords="axes fraction",
                xytext=(15, 0), textcoords="offset points", size=9.2,
                weight="semibold", va="bottom", annotation_clip=False)


def clean(ax, axis="y"):
    ax.set_axisbelow(True)
    ax.grid(axis=axis, lw=.42, color=GRID)


def finish(fig, n):
    fig.savefig(HERE / f"Fig{n}.pdf")
    fig.savefig(HERE / f"Fig{n}.png", dpi=400)
    plt.close(fig)


def read(name):
    return pd.read_csv(DATA / (name + ".csv"))




def climate():
    fig=plt.figure(figsize=(7.45,7.2))
    gs=fig.add_gridspec(5,2,left=.175,right=.978,top=.944,bottom=.10,hspace=.51,wspace=.35,
                        height_ratios=[1,1,1,.095,.88],width_ratios=[1.55,1])
    df=read("Fig1_hubs")
    colors=["#834B34",COPPER,"#D79A79","#E9BFA4","#F1DDCA","#FAF9F4",
            "#D9EDE8","#A8D7CE","#72B5A9",TEAL,"#17635F"]
    bounds=[-100,-50,-25,-15,-8,-3,3,8,15,25,50,100]
    cmap=ListedColormap(colors)
    norm=BoundaryNorm(bounds,cmap.N,clip=True)
    for i,tech in enumerate(SOURCES):
        ax=fig.add_subplot(gs[i,:])
        subset=df.loc[df.source.eq(tech)].pivot(index="hub",columns="year",values="anomaly_pct").loc[HUBS,YEARS]
        im=ax.imshow(subset,aspect="auto",cmap=cmap,norm=norm,interpolation="none",
                     extent=(1950.5,2025.5,7.5,-.5))
        ax.set_yticks(np.arange(8),HUB_LABELS,fontsize=8.1)
        ax.tick_params(axis="y",length=0,pad=4)
        ax.set_xticks([1951,1960,1970,1980,1990,2000,2010,2020,2025])
        if i<2: ax.tick_params(axis="x",labelbottom=False)
        # Climate-region separators are common to all three resources.
        for yy in (1.5,3.5,5.5,6.5): ax.axhline(yy,color="white",lw=.6)
        for sp in ax.spines.values():sp.set_visible(False)
        frame(ax,"ABC"[i],tech)
    cb_ax=fig.add_subplot(gs[3,:])
    cb_box=cb_ax.get_position()
    cb_ax.set_position([cb_box.x0,cb_box.y0+.019,cb_box.width,cb_box.height])
    cb=fig.colorbar(im,cax=cb_ax,orientation="horizontal",ticks=[-50,-25,-15,-8,-3,3,8,15,25,50],extend="both",extendfrac=.024)
    cb.ax.tick_params(labelsize=8.1);cb.outline.set_visible(False)
    cb_ax.set_xlabel("Annual supply departure from the 1991–2020 mean (%)",labelpad=1.4)
    ax=fig.add_subplot(gs[4,0])
    nat=read("Fig1_national")
    x=nat.year.to_numpy(); y=nat.anomaly_pct.to_numpy()
    ax.fill_between(x,0,y,where=y>=0,interpolate=True,color=PALE_TEAL);ax.fill_between(x,0,y,where=y<0,interpolate=True,color="#ECC7AD")
    ax.plot(x,y,color=INK,lw=.85);ax.axhline(0,color=SLATE,lw=.55)
    ax.set(xlim=(1951,2025),ylabel="Departure (%)",xlabel="Climate year",xticks=[1951,1970,1990,2010,2025]);clean(ax)
    frame(ax,"D","Eight-hub total")
    ax=fig.add_subplot(gs[4,1])
    val=read("Fig1_balance").per100.to_numpy()
    ax.barh([2,1,0],val,color=[GOLD,BLUE,ORANGE],height=.53)
    ax.set(yticks=[2,1,0],yticklabels=["Within hubs","Across hubs","Remaining"],xlabel="Per 100 units of deficit",xlim=(0,47),ylim=(-.7,2.7))
    for i,v in enumerate(val):ax.text(v+1,2-i,f"{v:.1f}",ha="left",va="center",size=8.1)
    ax.tick_params(axis="y",length=0);clean(ax,"x");frame(ax,"E","Weekly resource-deficit balance")
    finish(fig,1)


def flexibility():
    d=read("Fig2_reserve"); data=d.iloc[:,1:].to_numpy()
    fig=plt.figure(figsize=(7.45,5.3))
    gs=fig.add_gridspec(2,2,left=.101,right=.978,top=.858,bottom=.125,hspace=.64,wspace=.34,height_ratios=[1.18,1.0])
    ax=fig.add_subplot(gs[0,:])
    for k,(name,col) in enumerate(zip(RULES,POLICIES)):ax.plot(d.year,data[:,k],lw=(1.05 if k==0 else 1.35),color=col,label=name,ls=POLICY_LINES[k])
    ax.set(xlim=(1951,2025),ylim=(0,95),ylabel="Weekly reserve (% of B)",xlabel="Climate year")
    ax.set_xticks([1951,1960,1970,1980,1990,2000,2010,2020,2025]);clean(ax)
    frame(ax,"A","Year-specific reserve requirements")
    leg=ax.legend(ncols=4,loc="lower center",bbox_to_anchor=(.5,1.17),frameon=False,columnspacing=1.4,handlelength=2.1)
    ax=fig.add_subplot(gs[1,0])
    for k,col in enumerate(POLICIES):
        xx=np.sort(data[:,k]);yy=np.arange(1,76)/75*100
        ax.step(xx,yy,where="post",color=col,lw=1.35,ls=POLICY_LINES[k])
    ax.axhline(90,ls=":",color=SLATE,lw=.7)
    ax.text(91,88.5,"90% of years",ha="right",va="top",size=8.1,color=SLATE)
    ax.set(xlim=(0,94),ylim=(0,105),xlabel="Available reserve (% of B)",ylabel="Climate years covered (%)")
    clean(ax);frame(ax,"B","Reliability–reserve relationship")
    ax=fig.add_subplot(gs[1,1])
    # Use energy in units of mean issued-week demand, with exactly the same year on both axes.
    loc=data[:,0]; rem_pool=loc-data[:,1]; rem_delay=loc-data[:,2]
    ax.scatter(rem_delay,rem_pool,s=17,color=BLUE,lw=.45,edgecolors="white",alpha=.78,zorder=3)
    end=max(35,np.ceil(max(rem_delay.max(),rem_pool.max())/5)*5)
    ax.plot([0,end],[0,end],ls=(0,(3,2)),color=SLATE,lw=.7)
    ax.text(end*.96,end*.62,"Equal saving",color=SLATE,fontsize=8.1,ha="right")
    ax.set(xlim=(0,end),ylim=(0,end),xlabel="Deferral alone (pp of B)",ylabel="Pooling alone (pp of B)")
    clean(ax);frame(ax,"C","Spatial versus temporal flexibility")
    finish(fig,2)


def randomization():
    ds=read("Fig3_distribution"); summary=read("Fig3_summary")
    fig=plt.figure(figsize=(7.45,3.3)); gs=fig.add_gridspec(1,2,left=.098,right=.976,top=.835,bottom=.22,wspace=.28,width_ratios=[1.35,1])
    ax=fig.add_subplot(gs[0,0]);x=ds[ds.draw_type.eq("Reassigned years")]; r=summary.iloc[0]
    height=x["count"]/r.n*100; centers=(x.left+x.right)/2
    ax.bar(centers,height,width=(x.right-x.left)*.995,color="#DFC2AD",lw=0,zorder=2)
    ax.axvline(r["median"],color=COPPER_TEXT,lw=1.05,ls=(0,(3,2)),zorder=3)
    ax.axvline(r.observed,color=TEAL,lw=1.5,zorder=3)
    ax.text(r["median"]-.16,6.45,f"Reassigned\n{r['median']:.2f}%",ha="right",va="top",size=8.2,color=COPPER_TEXT)
    ax.text(r.observed+.16,6.45,f"Concurrent years\n{r.observed:.2f}%",ha="left",va="top",size=8.2,color=TEAL_TEXT)
    ax.set(xlabel="Planned weekly reserve (% of B)",ylabel="Share of draws (%)",xlim=(26,34.5),ylim=(0,7.1),xticks=[26,28,30,32,34],yticks=[0,2,4,6])
    clean(ax);frame(ax,"A","Year reassignment across regions")
    ax=fig.add_subplot(gs[0,1])
    for k,row in summary.iterrows():
        yy=1-k
        ax.plot([row.p025,row.p975],[yy,yy],color=COPPER,lw=2.0,solid_capstyle="round")
        ax.plot([row.p025,row.p975],[yy,yy],"|",color=COPPER_TEXT,ms=4.7,mew=.85)
        ax.scatter(row["median"],yy,s=24,color=COPPER_TEXT,zorder=3,edgecolors="white",linewidths=.4)
        ax.text(26.25,yy+.25,("Year reassignment" if k==0 else "Cyclic shifts")+f"  ·  {int(row.n):,} draws",size=8.1,va="bottom",weight="medium",bbox=dict(facecolor="white",edgecolor="none",pad=1.0),zorder=5)
        ax.text(26.25,yy-.23,f"Δ {row.gap_pp:.2f} pp    $p$ = {row.p_two:.4f}",size=8.1,va="top",color=SLATE)
    ax.axvline(r.observed,color=TEAL,lw=1.5)
    ax.set(xlim=(26,34.5),ylim=(-.6,1.6),yticks=[],xticks=[26,28,30,32,34],xlabel="Planned weekly reserve (% of B)")
    ax.spines["left"].set_visible(False);clean(ax,"x");frame(ax,"B","Median and 95% draw range")
    finish(fig,3)


def holdout():
    d=read("Fig4_folds"); ys=read("Fig4_years")
    fig=plt.figure(figsize=(7.45,6.15)); gs=fig.add_gridspec(3,2,left=.098,right=.976,top=.885,bottom=.13,wspace=.34,hspace=.76,height_ratios=[1.05,1.05,.58])
    h1=Line2D([],[],marker="o",ms=4,color=TEAL,label="Concurrent regional weather");h2=Line2D([],[],marker="s",ms=4,ls="--",color=COPPER,label="Regionally reassigned years")
    fig.legend(handles=[h1,h2],loc="upper center",ncol=2,frameon=False,bbox_to_anchor=(.535,.995))
    for i,(rule,title) in enumerate([("K10","Same-week delivery"),("K11","25% deferrable by up to two weeks")]):
        sub=d[d.rule.eq(rule)]; x=np.arange(5)
        period=[f"{v}–{w}" for v,w in zip(sub.start_year,sub.end_year)]
        ax=fig.add_subplot(gs[0,i])
        for kk,c,m,ls in [("reserve_same_pct",TEAL,"o","-"),("reserve_mixed_pct",COPPER,"s","--")]:
            ax.plot(x,sub[kk],ls=ls,marker=m,ms=4,color=c,lw=1.25)
        ax.set(xticks=x,xticklabels=period,ylabel="Selected reserve (% of B)",ylim=(0,38))
        ax.tick_params(axis="x",labelrotation=25,labelsize=8.1)
        plt.setp(ax.get_xticklabels(),ha="right",rotation_mode="anchor")
        clean(ax);frame(ax,"AB"[i],title)
        ax=fig.add_subplot(gs[1,i]); w=.34
        for k,(c,col,sh) in enumerate([(TEAL,"pass_O",-w/2),(COPPER,"pass_I",w/2)]):
            vals=sub[col].to_numpy()
            ax.bar(x+sh,vals,width=w*.88,color=c,hatch="//" if k else None,
                   edgecolor="#FCF9F3" if k else c,linewidth=0,zorder=3)
            for xx,v in zip(x+sh,vals):ax.text(xx,v+.36,str(v),ha="center",va="bottom",size=8.2,color=COPPER_TEXT if k else TEAL_TEXT,weight="semibold")
        ax.set(xticks=x,xticklabels=period,ylim=(0,17),ylabel="Years meeting target (of 15)",xlabel="Held-out evaluation period")
        ax.set_yticks([0,5,10,15]);ax.tick_params(axis="x",labelrotation=25,labelsize=8.1)
        plt.setp(ax.get_xticklabels(),ha="right",rotation_mode="anchor")
        clean(ax);frame(ax,"CD"[i],("Target met · same-week" if i==0 else "Target met · deferral"))
    ax=fig.add_subplot(gs[2,:]); mat=[]
    for rule in ["K10","K11"]:
        q=ys[ys.rule.eq(rule)]
        # Only three possible results in the archived rows; assert to prevent silently dropping a category.
        assert not ((q.pass_I==1)&(q.pass_O==0)).any()
        mat.append(np.select([(q.pass_O==1)&(q.pass_I==1),(q.pass_O==1)&(q.pass_I==0)],[0,1],default=2))
    cm=ListedColormap([PALE_BLUE,TEAL,ORANGE])
    ax.imshow(mat,aspect="auto",vmin=-.5,vmax=2.5,extent=(1950.5,2025.5,1.5,-.5),cmap=cm,interpolation="nearest")
    # A central tick distinguishes failure of both plans even in monochrome.
    for row, values in enumerate(mat):
        fail_years=YEARS[values==2]
        ax.plot(fail_years,np.full(fail_years.size,row),ls="none",marker="|",
                color="white",mew=.65,ms=3.2)
    ax.axhline(.5,color="white",lw=2)
    for bb in [1965.5,1980.5,1995.5,2010.5]:ax.axvline(bb,color="white",lw=1.3)
    ax.set(yticks=[0,1],yticklabels=["Same-week","Deferral"],xticks=[1951,1965,1980,1995,2010,2025])
    ax.tick_params(axis="y",length=0)
    swatches=[Patch(color=PALE_BLUE,label="Both meet target"),
              Patch(color=TEAL,label="Concurrent-weather plan only"),
              Patch(facecolor=ORANGE,edgecolor="white",hatch="||",linewidth=0,label="Neither meets target")]
    ax.legend(handles=swatches,ncol=3,frameon=False,loc="upper center",bbox_to_anchor=(.5,-.36),columnspacing=1.6,handlelength=1.4)
    frame(ax,"E","All 75 held-out climate years")
    finish(fig,4)


def natural_pairs():
    pr=read("Fig5_pairs"); s=read("Fig5_summary").set_index("exposure")
    fig=plt.figure(figsize=(7.45,5.7)); gs=fig.add_gridspec(2,2,left=.111,right=.975,top=.93,bottom=.17,wspace=.39,hspace=.62,height_ratios=[1,.72])
    names=["synchrony","persistence"]
    for i,(name,title) in enumerate(zip(names,["Regional synchrony","Local persistence"])):
        ax=fig.add_subplot(gs[0,i]); sub=pr[pr.exposure.eq(name)]
        ax.axhline(0,lw=.7,color=SLATE);ax.axvline(0,lw=.55,color=GRID)
        ax.scatter(sub.supply_gap_pct,sub.delta_per10k,marker=["o","s"][i],s=22,color=[BLUE,TEAL][i],edgecolors="white",lw=.55,zorder=4,alpha=.88)
        ax.set(xlim=(-5,5),ylim=(-650,500),xlabel="Supply difference: high − low (%)",ylabel="Gain difference: high − low (per 10,000)")
        ax.set_xticks([-5,-2.5,0,2.5,5]);clean(ax)
        frame(ax,"AB"[i],title)
        ax.text(.03,.89,f"{len(sub)} matched pairs (13 weeks)",ha="left",va="top",transform=ax.transAxes,color=SLATE,size=8.1)
    ax=fig.add_subplot(gs[1,0])
    for i,(name,col) in enumerate(zip(names,[BLUE,TEAL])):
        lo=s.loc[name,"low_rescue_per10k"];hi=s.loc[name,"high_rescue_per10k"];yy=1-i
        ax.plot([lo,hi],[yy,yy],color=col,lw=1.5)
        ax.scatter(lo,yy,s=32,facecolors="white",edgecolors=col,lw=1.1,zorder=3)
        ax.scatter(hi,yy,s=30,color=col,edgecolors="white",lw=.4,zorder=4)
        ax.text(lo,yy+.17,f"{lo:.0f}",ha="center",color=col,size=8.2)
        ax.text(hi,yy-.17,f"{hi:.0f}",ha="center",va="top",color=col,size=8.2)
    ax.set(yticks=[1,0],yticklabels=["Pooling","Deferral"],xlabel="On-time gains (per 10,000)",xlim=(0,625),ylim=(-.45,1.45),xticks=[0,200,400,600])
    ax.spines["left"].set_visible(False);ax.tick_params(axis="y",length=0)
    ax.legend(handles=[Line2D([],[],marker="o",color=SLATE,mfc="white",lw=0,ms=4,label="Lower indicator"),Line2D([],[],marker="o",color=SLATE,lw=0,ms=4,label="Higher indicator")],ncol=2,loc="upper center",bbox_to_anchor=(.5,-.30),frameon=False,columnspacing=1,handletextpad=.4)
    clean(ax,"x");frame(ax,"C","Mean gains in matched groups")
    ax=fig.add_subplot(gs[1,1])
    for i,name in enumerate(names):
        r=s.loc[name]; yy=1-i; col=[BLUE,TEAL][i]
        ax.hlines(yy, r.ci_low,r.ci_high,color=col,lw=2.0)
        ax.plot([r.ci_low,r.ci_high],[yy,yy],"|",color=col,ms=4.7,mew=.85)
        ax.plot(r.effect_per10k,yy,"o",color=col,ms=4.5,mec="white",mew=.5)
        ax.plot(r.reserve_effect_per10k,yy-.15,"D",ms=4,mfc="white",mec=col,mew=1)
        ax.text(-133,yy+.21,("Pooling  " if i==0 else "Deferral  ")+f"Δ {r.effect_per10k:+.0f}  ·  $p$ = {r.p_holm:.3f}",size=8.1)
    ax.axvline(0,color=SLATE,lw=.85,ls="--")
    ax.set(yticks=[],ylim=(-.45,1.45),xlim=(-138,55),xticks=[-100,-50,0,50],xlabel="High minus low (per 10,000)")
    ax.spines["left"].set_visible(False);clean(ax,"x")
    ax.legend(handles=[Line2D([],[],marker="o",color=SLATE,ms=4,label="Zero reserve, 95% interval"),Line2D([],[],marker="D",mfc="white",mec=SLATE,ms=4,lw=0,label="Fixed nonzero reserve")],frameon=False,ncol=1,loc="upper left",bbox_to_anchor=(.0,-.31),borderaxespad=0,labelspacing=.23)
    frame(ax,"D","Paired effects and uncertainty")
    finish(fig,5)




if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    args=parser.parse_args()
    for draw in (climate,flexibility,randomization,holdout,natural_pairs):draw()
