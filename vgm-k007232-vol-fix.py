#!/usr/bin/env python3
# K007232 channel volume adjustment
# Written by Valley Bell, 2025-06-23
import os
import sys
import gzip
import struct

K007232_ChannelVolume = [
	# chip #1
	[
		#left,right
		(1.0, 1.0),	# channel 0 - set mono
		None,	# channel 1 - keep as is
	],
	# chip #2
	[
		#left,right
		(1.0, 0.0),	# channel 0 - pan to the left
		(0.0, 1.0),	# channel 1 - pan to the right
	],
]

if len(sys.argv) <= 2:
	print("Usage: {} input.vgm output.vgm".format(sys.argv[0]))
	sys.exit(0)

VGM_CMD_LEN = [
	 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,    # 0x
	 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,    # 1x
	 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,    # 2x
	 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2,    # 3x
	 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 2,    # 4x
	 2, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,    # 5x
	 0, 3, 1, 1, 0, 0, 0, 0,12, 0, 0, 0, 0, 0, 0, 0,    # 6x
	 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,    # 7x
	 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,    # 8x
	 5, 5, 6,11, 1, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,    # 9x
	 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,    # Ax
	 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3,    # Bx
	 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4,    # Cx
	 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4,    # Dx
	 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5,    # Ex
	 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5,    # Fx
]

def ReadRelOfs(buffer, bufofs: int) -> int:
	val = struct.unpack_from("<I", buffer, bufofs)[0]
	return 0 if val == 0 else (bufofs + val)

def WriteRelOfs(buffer, bufofs: int, value: int) -> None:
	if value != 0:
		value -= bufofs
	struct.pack_into("<I", buffer, bufofs, value)
	return

def OpenVGMFile(filename: str):
	f = open(filename, "rb")
	sig = f.read(2)
	if sig == b'\x1F\x8B':
		f.close()
		return gzip.open(filename, "rb")
	else:
		f.seek(0)
		return f

with OpenVGMFile(sys.argv[1]) as f:
	isVGZ = (type(f) == gzip.GzipFile)
	sig = f.read(4)
	if sig != b"Vgm ":
		print("Not a VGM file!")
		sys.exit(1)
	f.seek(0)
	indata = bytearray(f.read())

# parse header
eofOfs = ReadRelOfs(indata, 0x04)
gd3Ofs = ReadRelOfs(indata, 0x14)
loopOfs = ReadRelOfs(indata, 0x1C)
dataOfs = ReadRelOfs(indata, 0x34)
if dataOfs == 0:
	dataOfs = 0x40
if eofOfs == 0:
	eofOfs = len(indata)

inpos = dataOfs
outdata = indata[0 : inpos] # copy header
outLoopOfs = loopOfs

k007state = [
	[
		{
			"vol_l_pos": None, "vol_l_val": None,
			"vol_r_pos": None, "vol_r_val": None,
		} for chn in range(2)
	] for chip in range(2)
]

# main processing
vgmend = False
while inpos < eofOfs and not vgmend:
	if inpos == loopOfs:
		outLoopOfs = len(outdata)
	cmd = indata[inpos]
	cmdlen = VGM_CMD_LEN[cmd]
	if cmdlen == 0:
		if cmd == 0x66: # end of command data
			vgmend = True
			cmdlen = 1
		elif cmd == 0x67:
			blklen = struct.unpack_from("<I", indata, inpos + 0x03)[0]
			cmdlen = 0x07 + (blklen & 0x7FFFFFF)
		else:
			print("Invalid command {} at offset {}".format(hex(cmd), hex(inpos)))
			break   # invalid command
	docopy = True

	if cmd == 0x41:
		chipid = (indata[inpos + 1] & 0x80) >> 7
		reg = indata[inpos + 1] & 0x7F
		val = indata[inpos + 2]
		if reg >= 0x10 and reg <= 0x13:	# channel volume
			chnid = (reg & 0x02) >> 1
			k007chn = k007state[chipid][chnid]
			if (reg & 0x01) == 0:
				# left channel
				k007chn["vol_l_pos"] = len(outdata)
				k007chn["vol_l_val"] = val
				posDiff = k007chn["vol_l_pos"] - k007chn["vol_r_pos"] if k007chn["vol_r_pos"] is not None else None
			else:
				# right channel
				k007chn["vol_r_pos"] = len(outdata)
				k007chn["vol_r_val"] = val
				posDiff = k007chn["vol_r_pos"] - k007chn["vol_l_pos"] if k007chn["vol_l_pos"] is not None else None
			if posDiff is not None and posDiff > 0x10:
				#print(f"Pos 0x{inpos:06X}: Ignoring Vol due to far distance {posDiff}")
				#print(f"    VolL[{chnid}] = 0x{k007chn['vol_l_val']:02X} (pos 0x{k007chn['vol_l_pos']:06X})")
				#print(f"    VolR[{chnid}] = 0x{k007chn['vol_r_val']:02X} (pos 0x{k007chn['vol_r_pos']:06X})")
				posDiff = None	# only take commands into account that are close to each other
			
			if posDiff is not None:
				k007preset = K007232_ChannelVolume[chipid][chnid]
				if k007preset is not None:
					docopy = False
					
					chnvol = None
					if k007chn["vol_l_val"] != 0 and k007chn["vol_r_val"] == 0:
						# original: left channel only
						chnvol = k007chn["vol_l_val"]
					elif k007chn["vol_l_val"] == 0 and k007chn["vol_r_val"] != 0:
						# original: right channel only
						chnvol = k007chn["vol_r_val"]
					elif k007chn["vol_l_val"] == k007chn["vol_r_val"]:
						# original: mono
						chnvol = k007chn["vol_l_val"]
					else:
						print(f"Error: partially panned volume on chip #{1+chipid}, channel {chnid}")
						print(f"    VolL = 0x{k007chn['vol_l_val']:02X} (pos 0x{k007chn['vol_l_pos']:06X})")
						print(f"    VolR = 0x{k007chn['vol_r_val']:02X} (pos 0x{k007chn['vol_r_pos']:06X})")
						sys.exit(1)
					
					vol_l = int(chnvol * k007preset[0] + 0.5)
					vol_r = int(chnvol * k007preset[1] + 0.5)
					
					if (reg & 0x01) == 0:
						outdata[k007chn["vol_r_pos"] + 0x02] = vol_r
						outdata.extend([cmd, (chipid << 7) | reg, vol_l])
					else:
						outdata[k007chn["vol_l_pos"] + 0x02] = vol_l
						outdata.extend([cmd, (chipid << 7) | reg, vol_r])
				k007chn["vol_l_pos"] = None
				k007chn["vol_r_pos"] = None

	if docopy:
		outdata += indata[inpos : inpos+cmdlen]
	inpos += cmdlen

# rewrite header offsets
if loopOfs != outLoopOfs:
	WriteRelOfs(outdata, 0x1C, outLoopOfs)
if gd3Ofs != 0:
	WriteRelOfs(outdata, 0x14, gd3Ofs - inpos + len(outdata))
# copy rest of the file
outdata += indata[inpos:]
# rewrite EOF offset
WriteRelOfs(outdata, 0x04, len(outdata))

# write VGM, with optional GZip compression
if isVGZ:
	with open(sys.argv[2], "wb") as f:
		with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=f, mtime=None) as zf:
			zf.write(outdata)
else:
	with open(sys.argv[2], "wb") as f:
		f.write(outdata)
