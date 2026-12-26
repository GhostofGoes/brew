"""SV-SGT, the fictional utility's tariff, on the rates of December 2026 (DESIGN.md §7.4).

The values are those of Public Service Company of Colorado (EIA 15466), from its
electric tariff (COLO. PUC No. 8 Electric) and its "Summary of Electric Rates as of
10-19-26", the last one it published before 2026-12-25. Each is the all-in rate of the
summary: the base rate raised by the general rate schedule adjustment (GRSA, 15.33 %,
Sheet 132), plus the riders, plus the three charges that are a percentage of the whole
bill (3.25 %, Sheets 150 to 152). ``sim/tests/test_power.py`` computes them again from
the base rates and the riders.

- Demand, Schedule SG (Sheet 43): distribution $11.15/kW-month, generation and
  transmission $26.63/kW in June to September and $19.45/kW in the other months, both
  on the highest 15-minute demand of the month, at any hour (Sheet 43B). SG also has a
  time-differentiated G&T charge, which bills the demand of the on-peak window only; a
  customer whose advanced meter arrived in 2026 pays it from April 2027 (Sheet 43A).
- Energy, Schedule SG-TOU (Sheets 51A and 51C): on-peak $0.37267/kWh in June to
  September and $0.22695/kWh in the other months, off-peak $0.09641/kWh. On-peak is
  weekdays except holidays, 16:00-21:00 in summer and 17:00-21:00 in winter.
- Fixed charge, Schedule SG: $105.76/month.
- Holidays: the tariff names eleven of them (Sheet 19, :func:`holidays`). It gives no
  rule for a holiday that falls on a weekend, so none moves to a weekday here.

:class:`Meter` integrates the site's import power into 15-minute demand
intervals, the monthly peak, TOU energy, and the month-to-date bill.
"""

from __future__ import annotations

import datetime as dt
import functools
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """The ``n``-th ``weekday`` (0 = Monday) of a month."""
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


@functools.lru_cache(maxsize=8)
def holidays(year: int) -> frozenset[dt.date]:
    """The eleven holidays of the utility's electric tariff (COLO. PUC No. 8,
    General Definitions, Sheet 19), on which the on-peak window does not apply."""
    return frozenset(
        {
            dt.date(year, 1, 1),
            _nth_weekday(year, 1, 0, 3),  # Martin Luther King, Jr. Day
            _nth_weekday(year, 2, 0, 3),  # Presidents' Day
            _nth_weekday(year, 6, 0, 1) - dt.timedelta(days=7),  # Memorial Day
            dt.date(year, 6, 19),  # Juneteenth
            dt.date(year, 7, 4),
            _nth_weekday(year, 9, 0, 1),  # Labor Day
            _nth_weekday(year, 10, 0, 1),  # Frances Xavier Cabrini Day
            dt.date(year, 11, 11),  # Veterans Day
            _nth_weekday(year, 11, 3, 4),  # Thanksgiving Day
            dt.date(year, 12, 25),
        }
    )


class Tariff(BaseModel):
    """SV-SGT rates, with every rider in them."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    distribution_demand_per_kw: float = 11.15
    gt_demand_summer_per_kw: float = 26.63
    gt_demand_other_per_kw: float = 19.45
    energy_onpeak_summer_per_kwh: float = 0.37267
    energy_onpeak_other_per_kwh: float = 0.22695
    energy_offpeak_per_kwh: float = 0.09641
    fixed_per_month: float = 105.76
    summer_months: tuple[int, ...] = (6, 7, 8, 9)
    onpeak_start_hour_summer: int = 16
    onpeak_start_hour: int = 17
    onpeak_end_hour: int = 21
    demand_interval_s: float = 900.0

    def summer(self, month: int) -> bool:
        """June to September."""
        return month in self.summer_months

    def onpeak(self, when: dt.datetime) -> bool:
        """Weekdays except holidays, 17:00-21:00, and from 16:00 in summer."""
        start = self.onpeak_start_hour_summer if self.summer(when.month) else self.onpeak_start_hour
        return (
            when.weekday() < 5
            and start <= when.hour < self.onpeak_end_hour
            and when.date() not in holidays(when.year)
        )

    def energy_rate(self, when: dt.datetime) -> float:
        """$/kWh at ``when``."""
        if not self.onpeak(when):
            return self.energy_offpeak_per_kwh
        if self.summer(when.month):
            return self.energy_onpeak_summer_per_kwh
        return self.energy_onpeak_other_per_kwh

    def demand_rate(self, month: int) -> float:
        """$/kW-month on the monthly peak: distribution plus G&T."""
        gt = (
            self.gt_demand_summer_per_kw
            if self.summer(month)
            else self.gt_demand_other_per_kw
        )
        return self.distribution_demand_per_kw + gt

    def annual_demand_rate(self) -> float:
        """$/kW-year of a peak held every month (the "each 50 kW" figure)."""
        return sum(self.demand_rate(m) for m in range(1, 13))

    def bill(self, energy_cost: float, peak_kw: float, month: int) -> float:
        """A monthly bill from its energy cost and peak demand."""
        return self.fixed_per_month + energy_cost + peak_kw * self.demand_rate(month)


class Meter(BaseModel):
    """Revenue meter: 15-minute demand, monthly peak, TOU energy, bill."""

    tariff: Tariff = Tariff()
    month: int = 0
    interval_start: float = 0.0
    interval_kwh: float = 0.0
    last_demand_kw: float = 0.0
    month_peak_kw: float = 0.0
    run_peak_kw: float = 0.0
    month_energy_cost: float = 0.0
    month_kwh: float = 0.0
    total_kwh: float = 0.0
    onpeak_kwh: float = 0.0

    def add(self, t_s: float, when: dt.datetime, import_kw: float, dt_s: float) -> None:
        """Record ``dt_s`` seconds of net import (export earns nothing here)."""
        if when.month != self.month:
            if self.month:
                # The interval that is running belongs to the old month.
                self._close(t_s, self.running_demand_kw(t_s))
            self.month = when.month
            self.month_peak_kw = self.month_energy_cost = self.month_kwh = 0.0
        kwh = max(import_kw, 0.0) * dt_s / 3600.0
        self.interval_kwh += kwh
        self.month_kwh += kwh
        self.total_kwh += kwh
        if self.tariff.onpeak(when):
            self.onpeak_kwh += kwh
        self.month_energy_cost += kwh * self.tariff.energy_rate(when)
        if t_s + dt_s - self.interval_start >= self.tariff.demand_interval_s:
            self._close(
                t_s + dt_s, self.interval_kwh * 3600.0 / self.tariff.demand_interval_s
            )

    def _close(self, t_s: float, demand_kw: float) -> None:
        """End the running interval at ``t_s`` with ``demand_kw`` and start the next."""
        self.last_demand_kw = demand_kw
        self.month_peak_kw = max(self.month_peak_kw, demand_kw)
        self.run_peak_kw = max(self.run_peak_kw, demand_kw)
        self.interval_kwh = 0.0
        self.interval_start = t_s

    def running_demand_kw(self, t_s: float) -> float:
        """Demand the current interval is heading for (its average so far),
        or the last completed interval's in the interval's first minute."""
        elapsed = t_s - self.interval_start
        if elapsed < 60.0:
            return self.last_demand_kw
        return self.interval_kwh * 3600.0 / elapsed

    @property
    def month_to_date_usd(self) -> float:
        """Month-to-date bill (the peak so far is billed in full)."""
        return self.tariff.bill(
            self.month_energy_cost, self.month_peak_kw, self.month or 1
        )
