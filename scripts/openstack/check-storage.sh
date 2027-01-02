#!/usr/bin/env bash

if (( $# != 2 )); then
    exit 2
fi

LC_ALL=C
free=$1
required=$2
pattern='^(0|[1-9][0-9]{0,5})$'

if [[ ! $free =~ $pattern || ! $required =~ $pattern || $required == 0 ]]; then
    exit 2
fi

if (( free >= required )); then
    exit 0
fi

exit 1
