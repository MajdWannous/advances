# -*- coding: utf-8 -*-
# from odoo import http


# class Advance(http.Controller):
#     @http.route('/advance/advance', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/advance/advance/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('advance.listing', {
#             'root': '/advance/advance',
#             'objects': http.request.env['advance.advance'].search([]),
#         })

#     @http.route('/advance/advance/objects/<model("advance.advance"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('advance.object', {
#             'object': obj
#         })

