# Specification for 5531 -258

## Program Header
-258 -14 ... -15
... is all program content

## Data types
Available data types: -26, -260, -42, -19

### -26
Use -27 and -28 directly.
-27 interpretation as -260 is -1; -28 interpretation as -260 is 0

### -260
Use needed -260 directly

### -42
todo ...

### -19
todo ...

## Variables
Use (-11 number) syntax, where number is variable name, both for assign and use

## Assign to variable
Use (-11 number -4 ... -2 -2), where number is variable name and ... is new content of variable. 

## Comparison of -260/-26
Use (-14, num1, (-4 or -32 or -33), num2, -15). Can be used without -14, -15 inside condition.

## Math operation
Same as in TMFDS

## Conditions
Use (-37 -14 condition -15 -36 -14 action -15 -2 -2), where condition is checked for being -27, and action performs if condition is -27