import streamlit as st
import pandas as pd
import requests
import altair as alt

"""
This is a Streamlit app for predicting bike rental demand using a pre-trained model.
The app allows users to upload a CSV file containing bike rental data and get predictions.
"""

st.title("Bike Rental Demand Predictor")

st.write("Upload a CSV file similar to the Kaggle dataset (with 'datetime', 'season', 'holiday', etc.)")

uploaded_file = st.file_uploader("Upload CSV", type=["csv"])

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)
    
    st.subheader("Raw Data Preview")
    st.dataframe(df.head())

    # Feature Engineering
    df['datetime'] = pd.to_datetime(df['datetime'])
    df['hour'] = df['datetime'].dt.hour
    df['weekday'] = df['datetime'].dt.weekday
    df['month'] = df['datetime'].dt.month
    df_fe = df.drop(columns=['datetime'])  # drop original datetime
    
    # Optional: reorder columns if needed to match training
    feature_cols = df_fe.columns.tolist()  # assumes model expects all remaining columns
    st.subheader("Transformed Features")
    st.dataframe(df_fe.head())

    if st.button("Predict"):
        # Send data to API
        try:
            response = requests.post(
                "http://localhost:5005/predict",
                json={"features": df_fe.values.tolist()}
            )
            print(df_fe.values.tolist())
            if response.status_code == 200:
                predictions = response.json()["predictions"]
                df['predicted_count'] = predictions
                
                st.subheader("Prediction Results")
                st.write(df[['datetime', 'predicted_count']])

                # Visualization
                chart = alt.Chart(df).mark_line().encode(
                    x='datetime:T',
                    y='predicted_count:Q',
                    tooltip=['datetime', 'predicted_count']
                ).properties(title="Predicted Bike Rentals Over Time")

                st.altair_chart(chart, use_container_width=True)
            else:
                st.error(f"API returned error: {response.text}")
        except Exception as e:
            st.error(f"Error contacting prediction API: {e}")
