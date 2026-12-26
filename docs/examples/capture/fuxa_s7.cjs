// The S7 server of the stand-in plant (plc-packaging), in a process of its own:
// node-snap7's server crashes when it shares a process with the other servers.
//
//   node fuxa_s7.cjs PKG_DIR     (forked by fuxa_plant.mjs, which talks to it by IPC)
//
// The server holds no data ("resourceless"): Snap7 hands each request over, as it
// does to OpenPLC's S7 plugin, and this process answers it from its image of the
// data blocks. A value that FUXA writes goes into the image and to the parent.
//
// Messages from the parent: {type: 'layout', dbs: {<db>: <size>}} once, then
// {type: 'values', items: [[db, byte, bit, isWord, raw], ...]} to set values.
// Messages to the parent: {type: 'started', ok}, and for each write
// {type: 'write', db, byte, bit, data}: bit is null when data is whole bytes.
const snap7 = require(process.argv[2] + '/node_modules/node-snap7');

const server = new snap7.S7Server();
const images = new Map(); // db -> Buffer
const DB = 0x84; // S7AreaDB, the area of a data block in a request
const BIT = 0x01; // S7WLBit: the start of such a request counts bits, not bytes

// tag.Size counts elements of tag.WordLen. node-snap7 makes the buffer that long
// in bytes, except for INT, DINT, and CHAR: it gives none for those, and FUXA
// writes none (the tags an operator may write are words).
server.on('readWrite', (sender, operation, tag, buffer, done) => {
  const image = tag.Area === DB ? images.get(tag.DBNumber) : undefined;
  const isBit = tag.WordLen === BIT;
  const byte = isBit ? tag.Start >> 3 : tag.Start;
  const bit = tag.Start & 7;
  if (!image || byte + buffer.length > image.length) {
    // node-snap7 has no way to refuse a request, so say it here.
    console.log('s7 request outside the data blocks', JSON.stringify(tag));
    done(buffer);
  } else if (operation === server.operationRead) {
    image.copy(buffer, 0, byte); // for a bit, Snap7 takes it out of its byte
    done(buffer);
  } else {
    if (isBit) { setBit(image, byte, bit, buffer[0] & 1); } else { buffer.copy(image, byte); }
    process.send({ type: 'write', db: tag.DBNumber, byte, bit: isBit ? bit : null, data: [...buffer] });
    done();
  }
});

function setBit(image, byte, bit, on) {
  image[byte] = on ? (image[byte] | (1 << bit)) : (image[byte] & ~(1 << bit));
}

process.on('message', (msg) => {
  if (msg.type === 'layout') {
    for (const [db, size] of Object.entries(msg.dbs)) { images.set(Number(db), Buffer.alloc(size)); }
    server.SetResourceless(true);
    process.send({ type: 'started', ok: server.StartTo('127.0.0.1') });
  } else if (msg.type === 'values') {
    for (const [db, byte, bit, word, raw] of msg.items) {
      const image = images.get(db);
      if (word) { image.writeUInt16BE(raw & 0xffff, byte); } else { setBit(image, byte, bit, raw); }
    }
  }
});
