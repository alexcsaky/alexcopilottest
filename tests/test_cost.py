from src.cost import CostMeter, OPUS_47_RATES
from src.analyser import Usage


def test_cost_meter_accumulates_input_and_output():
    m = CostMeter(rates=OPUS_47_RATES)
    m.add(Usage(input_tokens=1000, cached_input_tokens=0, output_tokens=200))
    m.add(Usage(input_tokens=1000, cached_input_tokens=0, output_tokens=200))
    # 2000 input * $15/M = $0.03; 400 output * $75/M = $0.03 -> $0.06
    assert abs(m.total() - 0.06) < 0.001


def test_cost_meter_applies_cached_rate():
    m = CostMeter(rates=OPUS_47_RATES)
    m.add(Usage(input_tokens=0, cached_input_tokens=1000, output_tokens=0))
    # 1000 cached input * $1.50/M = $0.0015
    assert abs(m.total() - 0.0015) < 0.0001


def test_cost_meter_reset_clears_totals():
    m = CostMeter(rates=OPUS_47_RATES)
    m.add(Usage(input_tokens=1000, cached_input_tokens=0, output_tokens=200))
    assert m.total() > 0
    m.reset()
    assert m.total() == 0.0
