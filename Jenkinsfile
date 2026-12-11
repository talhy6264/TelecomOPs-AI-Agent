pipeline {
    agent any

    environment {
        NOC_TOKEN = credentials('vercel_token')
    }
    stages {
        stage('Install') {
            steps {
                sh 'npm install'
                echo 'All Dependencies Install'
            }
        }

        stage('Test') {
            steps {
                sh 'npm run test'
                echo 'All Tests Successfull'
            }
        }

        stage('Build') {
            steps {
                sh 'npm run build'
            }
        }

        stage('Deploy') {
            steps {
                sh 'npx vercel --prod --yes --token=$NOC_TOKEN'
            }
        }
    }
}