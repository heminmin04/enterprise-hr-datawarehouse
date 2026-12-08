# -*- coding: utf-8 -*-
"""统一返回格式：前端只认 {code, msg, data} 这一种结构"""
from flask import jsonify


def ok(data=None, msg="success"):
    return jsonify({"code": 0, "msg": msg, "data": data})


def fail(msg="操作失败", code=400, data=None):
    return jsonify({"code": code, "msg": msg, "data": data}), 200
