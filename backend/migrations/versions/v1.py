from alembic import op

revision = "v1"
down_revision = None


def upgrade():
    for statement in SCHEMA.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    raise RuntimeError("Restore a database backup to revert the initial schema")


SCHEMA = """
create extension if not exists vector;
create table users(id serial primary key, email text unique not null, name text not null, role text not null check(role in ('admin','customer','driver','restaurant')), password text not null, sample boolean default false, active boolean default true);
create table customers(id int primary key references users);
create table addresses(id serial primary key, customer int references customers, address text, lat float, lng float);
create index addr_owner on addresses(customer,id desc);
create table restaurants(id int primary key references users,name text, cuisine text, address text,lat float,lng float, image text, prep int default 15, opened boolean default true);
create table food_categories(name text primary key);
create table menu_items(id serial primary key,restaurant int references restaurants,name text, category text references food_categories,price int check(price>0),veg boolean, tags text, image text, available boolean default true);
create index menu_by_shop on menu_items(restaurant);
create table menu_embeddings(item int primary key references menu_items, embedding vector(64));
create table drivers(id int primary key references users, lat float,lng float,online boolean default true);
create table delivery_zones(id serial primary key,name text,lat float,lng float,radius float);
create table orders(id serial primary key,customer int references customers, restaurant int references restaurants, driver int references drivers,status text not null,version int default 1,created float,updated float,due float,total int,fee int,eta int,lat float,lng float,address text,mode text,auto boolean,ikey text,fingerprint text,attempts int default 0,reason text default '',unique(customer,ikey));
create index orders_customer on orders(customer,id desc);
create index orders_shop on orders(restaurant,id desc);
create index orders_driver on orders(driver,id desc);
create index timers on orders(due) where due is not null;
create table order_items(order_id int references orders,item int references menu_items,name text,price int,qty int, primary key(order_id,item));
create table payments(order_id int primary key references orders,status text, amount int);
create table refunds(order_id int primary key references orders,amount int,created float);
create table driver_assignments(id serial primary key, order_id int references orders,driver int references drivers,status text,started float,expires float,unique(order_id,driver));
create unique index driver_single_job on driver_assignments(driver) where status in ('offered','active');
create unique index order_single_driver on driver_assignments(order_id) where status in ('offered','active');
create table driver_locations(id serial primary key, driver int references drivers,order_id int references orders,lat float,lng float,created float);
create table reviews(order_id int primary key references orders,restaurant int references restaurants,rating int check(rating between 1 and 5),comment text);
create index reviews_shop on reviews(restaurant);
create table notifications(id serial primary key,recipient int references users,order_id int references orders,message text,created float);
create index notification_owner on notifications(recipient,id desc);
create table outbox_events(id bigserial primary key,topic text,entity int,version int,body jsonb,due float, sent boolean default false, attempts int default 0);
create index unsent on outbox_events(due,id) where not sent;
create table processed_events(group_name text,event_id bigint,primary key(group_name,event_id));
create table audit_logs(id bigserial primary key,actor int,order_id int,action text,created float);
create table counters(name text primary key,count bigint default 0);
"""
