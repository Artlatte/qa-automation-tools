# -*- coding: utf-8 -*-
"""SoftAutoTest 内置演示被测系统：星云商城（Nebula Mall）。

单文件标准库实现：
  * 静态前端  GET /                     -> static/index.html
  * REST API  POST /api/login          登录换取 Token
              GET  /api/products       商品查询（keyword）
              GET  /api/cart           购物车
              POST /api/cart/items     加入购物车
              PUT  /api/cart/items/<id> 修改数量
              DELETE /api/cart/items/<id> 移除
              POST /api/orders         提交订单
              GET  /api/orders/<id>    订单详情
数据全部保存在内存，重启即重置，适合作为可反复回归的稳定被测对象。
"""
__version__ = "1.1.0"
