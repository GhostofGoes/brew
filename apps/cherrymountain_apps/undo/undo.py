"""SCORCH component: take back what a run left in minimega (DESIGN.md 15.6).

phenix runs no ``stop`` component after a run is canceled, and a run's
``cleanup`` stage alone can be started later (``phenix experiment scorch
--cleanup``). The ``qos`` and ``pcap`` components of phenix-apps do nothing in
that stage: they would report success and leave the impairment and the captures
in place. This component does their work there, for the ``qos`` and ``pcap``
components that the run lists in ``start``.
"""

from __future__ import annotations

from typing import Any, Final

from phenix_apps.apps.scorch import ComponentBase
from phenix_apps.common.logger import logger

#: minimega's errors for a capture that does not run: the normal case, after the
#: run's own ``stop`` ended it.
NO_CAPTURE: Final[tuple[str, ...]] = ("no capture", "not found")


class Undo(ComponentBase):
    """Clears the impairments and stops the captures of its run."""

    def __init__(self) -> None:
        ComponentBase.__init__(self, "undo")
        self.execute_stage()

    # execute_stage records what a stage returns; phenix-apps types it as ``-> None``.
    def cleanup(self) -> str:  # ty: ignore[incompatible-method-override]
        if self.dryrun:
            return "dry run"
        scorch: Any = self.extract_app("scorch").metadata
        started: list[str] = scorch.runs[self.run].get("start") or []
        done: list[str] = []
        failed: list[str] = []
        for component in scorch.components:
            # phenix defaults an omitted type to the name
            kind: str = component.get("type") or component.name
            if component.name not in started or kind not in ("qos", "pcap"):
                continue
            for vm in component.metadata.vms:
                host, interface = self.get_host_and_iface(vm)
                where: str = f"{host} interface {interface}"
                try:
                    if kind == "qos":
                        self.mm.clear_qos(host, interface)
                        done.append(f"cleared the qos of {where}")
                    else:
                        self.mm.capture_pcap_delete_vm(host, interface)
                        done.append(f"stopped the capture on {where}")
                except Exception as ex:
                    if kind == "pcap" and any(text in str(ex) for text in NO_CAPTURE):
                        logger.debug(f"no capture runs on {where}")
                    else:
                        # The others still have to be undone.
                        failed.append(f"{kind} on {where}: {ex}")
        for line in done:
            logger.info(line)
        if failed:
            raise RuntimeError("; ".join(failed))
        return "; ".join(done) or "nothing to undo"


def main() -> None:
    Undo()


if __name__ == "__main__":
    main()
