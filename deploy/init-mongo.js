const name = process.env.MONGO_INITDB_DATABASE;
db.getSiblingDB(name).createUser({
  user: process.env.MONGO_USER,
  pwd: process.env.MONGO_PASSWORD,
  roles: [{ role: "readWrite", db: name }],
});
