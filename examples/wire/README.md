# A device and the program that calls it

`device.lych` has the functions that the device offers, [examples/chip/wire.lych](../chip/wire.lych) is the device, `pc.lych` the program beside it. Without a board:

```
lychee run examples/wire/pc.lych
```

starts the simulator of an ESP32-C3 and calls its functions over its serial port. [std/wire](../../docs/modules/wire.md) has the rest.
