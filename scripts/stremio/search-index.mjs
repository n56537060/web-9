// Build-time only. Postings contain ascending row IDs, once per title and trigram.
export function packIndex(rows){
 const postings=new Map();
 rows.forEach((row,id)=>{
  const seen=new Set();
  for(const name of row.names)for(let i=0;i<=name.length-3;i++)seen.add(name.slice(i,i+3));
  for(const gram of seen){if(!postings.has(gram))postings.set(gram,[]);postings.get(gram).push(id);}
 });
 const width=rows.length<=65536?2:4,grams=Object.create(null);
 let count=0;for(const ids of postings.values())count+=ids.length;
 const bytes=Buffer.alloc(count*width);let offset=0;
 for(const [gram,ids] of postings){
  grams[gram]=[offset,ids.length];
  for(const id of ids){if(width===2)bytes.writeUInt16LE(id,offset*width);else bytes.writeUInt32LE(id,offset*width);offset++;}
 }
 return {rows,grams,width,postings:bytes.toString('base64')};
}
