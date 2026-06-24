from flask import Blueprint, render_template, request, redirect, url_for
from app.services import member_service

members_bp = Blueprint('members', __name__, url_prefix='/members')

@members_bp.route('/')
def list_members():
    members = member_service.get_all_members()
    return render_template('members/list.html', members=members)

@members_bp.route('/add', methods=['GET', 'POST'])
def add_member():
    if request.method == 'POST':
        member_code = member_service.add_member(request.form)
        return redirect(url_for('members.list_members'))
    return render_template('members/add.html')

@members_bp.route('/<int:member_id>')
def view_member(member_id):
    member = member_service.get_member(member_id)
    return render_template('members/view.html', member=member)