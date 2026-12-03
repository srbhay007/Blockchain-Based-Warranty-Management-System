# Blockchain-Based-Warranty-Management-System
Blockchain-Based Warranty Management System is a Python desktop application that securely manages product registration, warranty activation, and verification using blockchain technology and SHA-256 hashing.
# Blockchain-Based Warranty Management System

Python Tkinter desktop project for a blockchain-style warranty management system.

## Run

```bash
python warranty_blockchain.py
```

Optional QR support:

```bash
pip install "qrcode[pil]"
```

## Demo Accounts

- Admin: `admin` / `admin123`
- Manufacturer: `manufacturer` / `manu123`
- Seller: `seller` / `seller123`
- Customer: `customer` / `customer123`

At login, select the role that belongs to the account. The selected role is checked against the account stored in the database.

## Main Updates

### Customer privacy
Customers can only search, verify, transfer, generate QR/certificate, view reminders, and view blockchain records for products assigned to their own customer account. Other customers' product and contact details are not shown.

### Login role selector
The login screen has a role selector:
- Admin
- Manufacturer
- Seller
- Customer

### Password management
Every logged-in user has **Change Password**. The user must enter the current password and confirm the new password.

### Admin user management
Admin has **Manage Users**, where the admin can:
- Create accounts
- Edit username, name, and role
- Set a new password while editing an account
- Delete accounts (except the currently logged-in admin)

### Admin product records
**All Product Entries** is Admin-only and displays complete product/customer information, including deleted records, with horizontal and vertical scrolling.

### Dashboard layout
Modules use a two-column layout. Each module occupies half of the available width and the next module moves to the next position/row.

### Themes
Use the theme button to switch between Light and Dark themes. The login page also has the theme switch.

### Existing functionality retained
- Product registration
- Warranty activation
- Warranty verification
- Search
- Warranty transfer
- Warranty certificate
- QR generation
- Admin product edit
- Warranty extension
- Product delete/restore
- Transaction history
- Blockchain ledger
- Blockchain verification
- Expiry reminders

## Files created at runtime

- `warranty_system.db` — SQLite database
- `blockchain.json` — linked SHA-256 blockchain ledger

## Data Persistence and Warranty Activation
- `warranty_system.db` and `blockchain.json` are stored in the same folder as `warranty_blockchain.py`, so records remain available after closing and reopening the application.
- Product registration creates a saved product with warranty status **NOT ACTIVE YET**.
- Warranty activation is available only to **Admin, Manufacturer, and Seller**.
- After activation, the warranty status becomes **ACTIVE** (or **EXPIRED** after the end date).
- The activation event is saved in SQLite and recorded in the blockchain ledger.

### Single Module Window Fix
Only one module window can be open at a time. When a user opens another module, the previously open module window is automatically closed. This applies to registration, search, password change, admin screens, transaction history and blockchain view. Closing a module also clears its active-window reference safely.
