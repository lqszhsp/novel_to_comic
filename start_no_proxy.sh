#!/bin/bash
export NO_PROXY="ai.t8star.cn,localhost,127.0.0.1"
export no_proxy="ai.t8star.cn,localhost,127.0.0.1"
exec venv/bin/python3 main.py
