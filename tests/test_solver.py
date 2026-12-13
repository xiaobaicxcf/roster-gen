from pathlib import Path
import yaml
import pytest
from roster_gen.model import load_config, ConfigError
from roster_gen.solver import solve, NoSolutionError
from roster_gen.validate import validate, statistics

EXAMPLE=Path(__file__).parents[1]/'examples/fire-team-dec.yaml'
def test_example():
    c=load_config(EXAMPLE); r=solve(c,tries=300,seed=11); assert validate(c,r)==[]
    s=statistics(c,r); drivers=[p.name for p in c.people if p.role=='司机']; counts=[s['night_counts'][n] for n in drivers]
    assert max(counts)-min(counts)<=1; assert min(s['on_duty_counts'].values())>=4
    assert all(s['rest_counts'][p.name]==p.rest_days for p in c.people)
    assert set(r['nights'][31])==set(drivers)
def test_pinned(tmp_path):
    data=yaml.safe_load(EXAMPLE.read_text(encoding='utf-8')); data['people'][0]['pinned_rest']=[4,5]
    f=tmp_path/'c.yaml'; f.write_text(yaml.safe_dump(data,allow_unicode=True),encoding='utf-8'); c=load_config(f); assert {4,5}<=set(solve(c,300,5)['rests']['张三'])
def test_impossible():
    data=yaml.safe_load(EXAMPLE.read_text(encoding='utf-8')); data['rules']['night_per_night']=4
    with pytest.raises(NoSolutionError): solve(load_config(EXAMPLE) if False else __import_config(data),3,1)
def __import_config(data):
    from roster_gen.model import Config,Person,Rules
    return Config(2026,12,[Person(x['name'],x['role'],x['rest_days'],x['rest_blocks']) for x in data['people']],Rules(**data['rules']))
def test_bad_blocks(tmp_path):
    data=yaml.safe_load(EXAMPLE.read_text(encoding='utf-8')); data['people'][0]['rest_blocks']=[2]
    f=tmp_path/'bad.yaml'; f.write_text(yaml.safe_dump(data,allow_unicode=True),encoding='utf-8')
    with pytest.raises(ConfigError,match='rest_blocks'): load_config(f)
