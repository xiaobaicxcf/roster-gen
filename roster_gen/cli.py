import argparse, random, sys
from pathlib import Path
from .model import load_config, ConfigError
from .solver import solve, NoSolutionError
from .validate import validate, statistics
from .excel import export_excel

def main(argv=None):
    ap=argparse.ArgumentParser(prog='roster-gen'); ap.add_argument('config'); ap.add_argument('-o','--output'); ap.add_argument('--seed',type=int); ap.add_argument('--tries',type=int,default=200); args=ap.parse_args(argv)
    try:
        c=load_config(args.config); seed=args.seed if args.seed is not None else random.randrange(2**32); print(f'使用种子：{seed}')
        roster=solve(c,args.tries,seed); errors=validate(c,roster)
        if errors: raise RuntimeError('求解结果校验失败：'+'；'.join(errors))
        output=args.output or f'{c.year}年{c.month}月排班表.xlsx'; export_excel(c,roster,output); s=statistics(c,roster)
        for p in c.people: print(f"{p.name}：夜班 {s['night_counts'][p.name]} 次，休息 {s['rest_counts'][p.name]} 天")
        vals=list(s['on_duty_counts'].values()); print(f"晚间在岗人数：最少 {min(vals)}，最多 {max(vals)}"); print(f'输出文件：{Path(output).resolve()}'); return 0
    except ConfigError as e: print(f'配置错误：{e}',file=sys.stderr); return 2
    except NoSolutionError as e: print(f'无解：{e}',file=sys.stderr); return 1
    except Exception as e: print(str(e),file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
