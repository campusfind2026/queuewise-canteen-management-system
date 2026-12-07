import qrcode

website_url = "http://192.168.1.10:5000"

qr = qrcode.make(website_url)

qr.save("QueueWise_QR.png")

print("QueueWise QR Code created successfully!")
print("Scan this QR code using your phone.")