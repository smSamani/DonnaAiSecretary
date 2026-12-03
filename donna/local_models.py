"""Optional fully local ONNX models. No network calls at inference time.
Models are downloaded/pinned separately; do not run unverified remote Python code."""
from __future__ import annotations
import asyncio, threading
from pathlib import Path

class LocalE5Embedder:
    model="intfloat/multilingual-e5-base:onnx-q8:768"
    def __init__(self,directory):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.directory=Path(directory)
        self.tokenizer=Tokenizer.from_file(str(self.directory/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=384)
        self.tokenizer.enable_padding()
        opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(self.directory/'model.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
        self.inputs={i.name for i in self.session.get_inputs()}
        self.lock=threading.Lock()
    def _encode(self,texts,prefix):
        import numpy as np
        vectors=[]
        with self.lock:
            for i in range(0,len(texts),16):
                enc=self.tokenizer.encode_batch([prefix+t for t in texts[i:i+16]])
                ids=np.asarray([e.ids for e in enc],dtype=np.int64)
                mask=np.asarray([e.attention_mask for e in enc],dtype=np.int64)
                types=np.asarray([e.type_ids for e in enc],dtype=np.int64)
                data={'input_ids':ids,'attention_mask':mask,'token_type_ids':types}
                out=self.session.run(None,{k:v for k,v in data.items() if k in self.inputs})[0]
                if out.ndim==3:
                    out=(out*mask[...,None]).sum(axis=1)/np.maximum(mask.sum(axis=1)[:,None],1)
                out=out/np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-12)
                if out.shape[1]!=768:raise ValueError('Unexpected local embedding dimensions')
                vectors.extend(out.astype(float).tolist())
        return vectors
    async def embed(self,texts):return await asyncio.to_thread(self._encode,texts,'passage: ')
    async def embed_query(self,texts):return await asyncio.to_thread(self._encode,texts,'query: ')

class LocalCrossEncoder:
    model="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1:onnx-qint8-arm64"
    def __init__(self,directory):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        path=Path(directory);self.tokenizer=Tokenizer.from_file(str(path/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=384);self.tokenizer.enable_padding()
        opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(path/'model.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
        self.inputs={i.name for i in self.session.get_inputs()};self.lock=threading.Lock()
    def _score(self,query,texts):
        import numpy as np
        scores=[]
        with self.lock:
            for i in range(0,len(texts),16):
                enc=self.tokenizer.encode_batch([(query,t) for t in texts[i:i+16]])
                data={'input_ids':np.asarray([e.ids for e in enc],dtype=np.int64),'attention_mask':np.asarray([e.attention_mask for e in enc],dtype=np.int64),'token_type_ids':np.asarray([e.type_ids for e in enc],dtype=np.int64)}
                out=self.session.run(None,{k:v for k,v in data.items() if k in self.inputs})[0]
                scores.extend(out.reshape(-1).astype(float).tolist())
        if len(scores)!=len(texts):raise ValueError('Unexpected reranker output')
        return scores
    async def score(self,query,texts):return await asyncio.to_thread(self._score,query,texts)

class LocalGranite97Embedder(LocalE5Embedder):
    """97M multilingual ModernBERT, native 384 dimensions, no instruction prefix.
    Kept separate from 768-dimensional PG stores until deployment schema is selected."""
    model="ibm-granite/granite-embedding-97m-multilingual-r2:onnx-int8:384"
    def _encode(self,texts,prefix=''):
        import numpy as np
        vectors=[]
        with self.lock:
            for i in range(0,len(texts),16):
                enc=self.tokenizer.encode_batch(texts[i:i+16])
                data={'input_ids':np.asarray([e.ids for e in enc],dtype=np.int64),'attention_mask':np.asarray([e.attention_mask for e in enc],dtype=np.int64),'token_type_ids':np.asarray([e.type_ids for e in enc],dtype=np.int64)}
                out=self.session.run(None,{k:v for k,v in data.items() if k in self.inputs})[0]
                if out.ndim==3:out=out[:,0,:]
                out=out/np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-12)
                if out.shape[1]!=384:raise ValueError('Unexpected Granite embedding dimensions')
                vectors.extend(out.astype(float).tolist())
        return vectors
    async def embed(self,texts):return await asyncio.to_thread(self._encode,texts)
    async def embed_query(self,texts):return await asyncio.to_thread(self._encode,texts)
