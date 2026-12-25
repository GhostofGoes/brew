# undo Component

SCORCH component that takes back what a run left in minimega: it clears the
`qos` impairments and stops the `pcap` captures that the run started
([DESIGN.md 15.6](../../../docs/DESIGN.md#156-scorch-pipelines)).

```
type:   undo
exe:    phenix-scorch-component-undo
stages: cleanup
```

After a run is canceled (Ctrl+C, or the stop button of the SCORCH page), phenix
runs no component of its `stop` stage. Its remedy is the `cleanup` stage, which
`phenix experiment scorch <experiment> --run <N> --cleanup` runs alone. The
`qos` and `pcap` components of phenix-apps do nothing in that stage, so listing
them there reports success and leaves the network impaired and the captures
running. List this component instead.

It has no metadata. In `cleanup` it looks at the components that its run lists in
`start`. For each VM interface of a `qos` component it runs `clear qos`, and for
each one of a `pcap` component it ends the capture. The capture files stay. After
a run whose `stop` stage already did both, it finds nothing left and passes.

## Example

```yaml
components:
  - name: slow-link
    type: qos
    metadata:
      vms:
        - hostname: plc-packaging
          interface: IF1
          delay: 50ms
  - name: undo
    type: undo
runs:
  - configure: []
    start: [slow-link]
    stop: [slow-link]
    cleanup: [undo]
```

## Limitations

- It undoes only `qos` and `pcap`. An event that `plantevent` posted needs its
  opposite (`utility-breaker` `close`, `withdraw-batch`) in `stop` and in `cleanup`.
- It reads the run's own `start` list, not those of a `loop` in it.
- When minimega refuses a command, the other interfaces are still done. Then the
  stage fails and names what is left.
