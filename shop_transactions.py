"""Pure shop rules shared by read endpoints and atomic Firebase transactions."""
import copy
import hashlib
import math


class ChangeRejected(ValueError):
    def __init__(self, message, status=400, code='invalid_change'):
        super().__init__(message)
        self.status, self.code = status, code


def records(value):
    if value is None:
        return []
    values = value.values() if isinstance(value, dict) else value
    if not isinstance(values, (list, tuple)) and not isinstance(value, dict):
        raise ChangeRejected('Stored records could not be checked. Please retry.', 503)
    return [item for item in values if isinstance(item, dict)]


def email(value):
    return str(value or '').strip().lower()


def inventory_with_defaults(value):
    inventory = copy.deepcopy(records(value))
    existing = {str(item.get('id')) for item in inventory}
    for item in DEFAULT_INVENTORY:
        if str(item['id']) not in existing:
            inventory.append(copy.deepcopy(item))
    return inventory


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ChangeRejected('Stored shop values need administrator review.', 409, 'invalid_shop_values')
    return value


def balance(root, account):
    earned = sum(10 for log in records(root.get('attendance')) if email(log.get('email')) == account and log.get('type') == 'Time In')
    earned += sum(number(row.get('score', 0)) * 5 for row in records(root.get('recitations')) if email(row.get('studentEmail')) == account)
    spent = sum(number(row.get('price', 0)) for row in records(root.get('purchases')) if email(row.get('studentEmail')) == account and not row.get('voided'))
    return max(0, earned - spent)


def receipt_id(account, request_id):
    return hashlib.sha256(f'{account}:{request_id}'.encode()).hexdigest()


def redeem(current, caller_email, target_email, item_id, request_id, timestamp):
    """One root transaction is required by the existing multi-collection schema."""
    root = copy.deepcopy(current or {})
    users = records(root.get('users'))
    caller = next((u for u in users if email(u.get('email')) == caller_email), None)
    user = next((u for u in users if email(u.get('email')) == target_email), None)
    if not caller or not user:
        raise ChangeRejected('Account not found. Please sign in again.', 404, 'account_missing')
    if caller.get('role') != 'admin' and caller_email != target_email:
        raise ChangeRejected('You cannot redeem on behalf of another account.', 403)
    operation = receipt_id(target_email, request_id)
    purchases = records(root.get('purchases'))
    prior = next((p for p in purchases if p.get('id') == operation), None)
    if prior:
        if str(prior.get('itemId')) != str(item_id):
            raise ChangeRejected('This request was already used for another reward.', 409, 'request_conflict')
        if prior.get('voided'):
            raise ChangeRejected('This redemption was cancelled. Start a new redemption.', 409, 'request_voided')
        return root
    inventory = inventory_with_defaults(root.get('inventory'))
    item = next((i for i in inventory if str(i.get('id')) == str(item_id)), None)
    if not item:
        raise ChangeRejected('Item not found.', 404)
    stock = number(item.get('stock', 0))
    price = number(item.get('price', 0))
    if stock < 1:
        raise ChangeRejected('Out of stock.', 409, 'out_of_stock')
    if user.get('role') != 'admin' and balance(root, target_email) < price:
        raise ChangeRejected('Insufficient SHORE coins. Refresh your balance and try again.', 409, 'insufficient_coins')
    if item.get('itemType') == 'border':
        owned = list(user.get('ownedBorders') or [])
        if str(item_id) in {str(value) for value in owned}:
            raise ChangeRejected('You already own this avatar border.', 409, 'already_owned')
        user['ownedBorders'] = owned + [item['id']]
    item['stock'] = stock - 1
    root['inventory'] = inventory
    purchase = {'id': operation, 'requestId': request_id, 'studentEmail': target_email,
                'itemId': item['id'], 'price': price, 'timestamp': timestamp}
    raw_purchases = root.get('purchases')
    if isinstance(raw_purchases, dict):
        raw_purchases[operation] = purchase
    else:
        root['purchases'] = list(raw_purchases or []) + [purchase]
    # User objects refer to the copied root, retaining its list/dict shape and other fields.
    return root

DEFAULT_INVENTORY = [{'id': 1,
  'name': 'Yellow Pad Paper',
  'price': 200,
  'stock': 50,
  'iconType': 'StickyNote',
  'color': 'bg-yellow-100 text-yellow-600',
  'imageUrl': '/paper.jpg'},
 {'id': 2,
  'name': '₱20 Mobile Load',
  'price': 200,
  'stock': 50,
  'iconType': 'Smartphone',
  'color': 'bg-indigo-100 text-indigo-600',
  'imageUrl': '/load20.png'},
 {'id': 3,
  'name': 'Drinks',
  'price': 150,
  'stock': 50,
  'iconType': 'CupSoda',
  'color': 'bg-cyan-100 text-cyan-600',
  'imageUrl': '/drinks.png'},
 {'id': 4,
  'name': 'Pen',
  'price': 100,
  'stock': 50,
  'iconType': 'PenTool',
  'color': 'bg-blue-100 text-blue-600',
  'imageUrl': '/pen.png'},
 {'id': 5,
  'name': 'Assorted Snacks',
  'price': 200,
  'stock': 50,
  'iconType': 'Cookie',
  'color': 'bg-orange-100 text-orange-600',
  'imageUrl': '/snacks.png'},
 {'id': 6,
  'name': '₱10 Cash',
  'price': 100,
  'stock': 50,
  'iconType': 'Banknote',
  'color': 'bg-emerald-100 text-emerald-600',
  'imageUrl': '/10_pesos.png'},
 {'id': 'border_fire',
  'name': 'Fire Streak Border',
  'price': 500,
  'stock': 99999,
  'itemType': 'border',
  'iconType': 'Flame',
  'color': 'bg-orange-100 text-orange-600',
  'borderStyle': 'fire'},
 {'id': 'border_cyber',
  'name': 'Cyber Diamond Border',
  'price': 1000,
  'stock': 99999,
  'itemType': 'border',
  'iconType': 'Hexagon',
  'color': 'bg-cyan-100 text-cyan-600',
  'borderStyle': 'cyber'},
 {'id': 'border_gold',
  'name': 'Gold Tier Border',
  'price': 1500,
  'stock': 99999,
  'itemType': 'border',
  'iconType': 'Crown',
  'color': 'bg-yellow-100 text-yellow-600',
  'borderStyle': 'gold'},
 {'id': 'border_shore',
  'name': 'Ocean Shore Border',
  'price': 800,
  'stock': 99999,
  'itemType': 'border',
  'iconType': 'Waves',
  'color': 'bg-blue-100 text-blue-600',
  'borderStyle': 'shore'},
 {'id': 'border_nebula',
  'name': 'Cosmic Nebula Border',
  'price': 1200,
  'stock': 99999,
  'itemType': 'border',
  'iconType': 'Sparkles',
  'color': 'bg-purple-100 text-purple-600',
  'borderStyle': 'nebula'}]
