db["template-fields"].createIndex({ "@id": 1 }, { unique: true });
db["template-elements"].createIndex({ "@id": 1 }, { unique: true });
db["templates"].createIndex({ "@id": 1 }, { unique: true });
db["template-instances"].createIndex({ "@id": 1 }, { unique: true });
db["value-constraints"].createIndex({ "@id": 1 }, { unique: true });
db["value-constraints"].createIndex({ "pav:previousVersion": 1 }, {
  unique: true, partialFilterExpression: { "pav:previousVersion": { $type: "string" } }
});
