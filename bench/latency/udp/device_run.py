import websocket,time
print('TOKEN_REQUIRED',flush=True);token=input()
sock=peer('<KVM_TAILNET_IP>','<SERVER_TAILNET_IP>')  # fill in, this runs on the KVM
w=websocket.create_connection('ws://127.0.0.1/api/stream/h264/direct',cookie='nano-kvm-token='+token,timeout=4)
t=time.monotonic()
i=0
while time.monotonic()-t<14:
 data=w.recv()
 if not isinstance(data,bytes):continue
 for packet in fragments(i,data):
  try:sock.send(packet)
  except ConnectionRefusedError:break
 i+=1
print(i,'frames')
w.close()
