# encode trace for the named cases

`cycle = 2 * num_rails - 2`; each rail emits its down-stroke letter at `down_pos` and, on a middle rail, its up-stroke letter at `up_pos = down_pos + cycle - 2 * rail`.

## encode with two rails: encode("XOXOXOXOXOXOXOXOXO", 2) == "XXXXXXXXXOOOOOOOOO"

cycle = 2

| rail | middle? | picks (stroke:pos=char) | emitted |
|---|---|---|---|
| 0 | no | down:0=X, down:2=X, down:4=X, down:6=X, down:8=X, down:10=X, down:12=X, down:14=X, down:16=X | `XXXXXXXXX` |
| 1 | no | down:1=O, down:3=O, down:5=O, down:7=O, down:9=O, down:11=O, down:13=O, down:15=O, down:17=O | `OOOOOOOOO` |

## encode with three rails: encode("WEAREDISCOVEREDFLEEATONCE", 3) == "WECRLTEERDSOEEFEAOCAIVDEN"

cycle = 4

| rail | middle? | picks (stroke:pos=char) | emitted |
|---|---|---|---|
| 0 | no | down:0=W, down:4=E, down:8=C, down:12=R, down:16=L, down:20=T, down:24=E | `WECRLTE` |
| 1 | yes | down:1=E, up:3=R, down:5=D, up:7=S, down:9=O, up:11=E, down:13=E, up:15=F, down:17=E, up:19=A, down:21=O, up:23=C | `ERDSOEEFEAOC` |
| 2 | no | down:2=A, down:6=I, down:10=V, down:14=D, down:18=E, down:22=N | `AIVDEN` |

## encode with ending in the middle: encode("EXERCISES", 4) == "ESXIEECSR"

cycle = 6

| rail | middle? | picks (stroke:pos=char) | emitted |
|---|---|---|---|
| 0 | no | down:0=E, down:6=S | `ES` |
| 1 | yes | down:1=X, up:5=I, down:7=E | `XIE` |
| 2 | yes | down:2=E, up:4=C, down:8=S | `ECS` |
| 3 | no | down:3=R | `R` |
