from flask import Flask, request, jsonify
import joblib
import numpy as np
import os

# Load the pre-trained model
root_dir = os.path.dirname(os.path.abspath(__file__))
model_path = os.path.join(root_dir, 'rf_model.joblib')

model = joblib.load(model_path)
app = Flask(__name__)

@app.route('/predict', methods=['POST'])
def predict():
    data = request.get_json()
    features = np.array(data['features'])
    prediction = model.predict(features)
    print(type(prediction))
    return jsonify({'predictions': prediction.tolist()})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5005)
