-- Sarv System / MySQL 8+ / utf8mb4
-- Initial schema only; back up before migrations.
SET NAMES utf8mb4;

CREATE TABLE banners (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(180) NOT NULL, 
	subtitle VARCHAR(250) NOT NULL, 
	image VARCHAR(255) NOT NULL, 
	url VARCHAR(255) NOT NULL, 
	position VARCHAR(32) NOT NULL, 
	active BOOL NOT NULL, 
	sort_order INTEGER NOT NULL, 
	PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE categories (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(100) NOT NULL, 
	slug VARCHAR(100) NOT NULL, 
	icon VARCHAR(40) NOT NULL, 
	sort_order INTEGER NOT NULL, 
	active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE contact_messages (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(190) NOT NULL, 
	subject VARCHAR(180) NOT NULL, 
	body TEXT NOT NULL, 
	handled BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE coupons (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(40) NOT NULL, 
	percent INTEGER NOT NULL, 
	min_subtotal BIGINT NOT NULL, 
	usage_limit INTEGER NOT NULL, 
	used_count INTEGER NOT NULL, 
	expires_at DATETIME, 
	active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE posts (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(180) NOT NULL, 
	slug VARCHAR(190) NOT NULL, 
	excerpt VARCHAR(350) NOT NULL, 
	body TEXT NOT NULL, 
	cover VARCHAR(255) NOT NULL, 
	published BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE settings (
	`key` VARCHAR(60) NOT NULL, 
	value TEXT NOT NULL, 
	PRIMARY KEY (`key`)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE subscribers (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	email VARCHAR(190) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(190) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	`role` VARCHAR(16) NOT NULL, 
	active BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER, 
	action VARCHAR(250) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE orders (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	number VARCHAR(24) NOT NULL, 
	user_id INTEGER, 
	customer_name VARCHAR(100) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	email VARCHAR(190) NOT NULL, 
	city VARCHAR(100) NOT NULL, 
	address VARCHAR(600) NOT NULL, 
	postal_code VARCHAR(10) NOT NULL, 
	notes VARCHAR(1000) NOT NULL, 
	subtotal BIGINT NOT NULL, 
	shipping BIGINT NOT NULL, 
	discount BIGINT NOT NULL, 
	total BIGINT NOT NULL, 
	coupon_code VARCHAR(40) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	payment_method VARCHAR(20) NOT NULL, 
	payment_status VARCHAR(20) NOT NULL, 
	idempotency_key VARCHAR(80) NOT NULL, 
	stock_restored BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	UNIQUE (idempotency_key)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_orders_user_id ON orders (user_id);
CREATE INDEX ix_orders_status ON orders (status);
CREATE INDEX ix_orders_created_at ON orders (created_at);
CREATE UNIQUE INDEX ix_orders_number ON orders (number);

CREATE TABLE products (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	sku VARCHAR(60) NOT NULL, 
	name VARCHAR(180) NOT NULL, 
	slug VARCHAR(190) NOT NULL, 
	category_id INTEGER NOT NULL, 
	price BIGINT NOT NULL, 
	compare_at_price BIGINT NOT NULL, 
	stock INTEGER NOT NULL, 
	initial_stock INTEGER NOT NULL, 
	image VARCHAR(255) NOT NULL, 
	short_description VARCHAR(350) NOT NULL, 
	description TEXT NOT NULL, 
	specs TEXT NOT NULL, 
	featured BOOL NOT NULL, 
	deal BOOL NOT NULL, 
	active BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (sku), 
	UNIQUE (slug), 
	FOREIGN KEY(category_id) REFERENCES categories (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_products_created_at ON products (created_at);
CREATE INDEX ix_product_active_category ON products (active, category_id);

CREATE TABLE order_events (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	note VARCHAR(500) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE order_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER NOT NULL, 
	product_id INTEGER, 
	name VARCHAR(180) NOT NULL, 
	sku VARCHAR(60) NOT NULL, 
	image VARCHAR(255) NOT NULL, 
	unit_price BIGINT NOT NULL, 
	quantity INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id), 
	FOREIGN KEY(product_id) REFERENCES products (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_order_items_order_id ON order_items (order_id);
